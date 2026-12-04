"""Operaciones que mueven dinero. Cada una corre en una sola transacción."""
import sqlite3

import json

from core import (POOLS, add_ledger, add_pool, audit, compute_split, db, now, tx, usd, valid_distribution,
                  withdraw_fee)


def approve_submission(sub_id, admin_id):
    with tx() as d:
        s = d.execute("SELECT * FROM submissions WHERE id = ?", (sub_id,)).fetchone()
        if not s or s["status"] != "pending":
            return False, "Esa tarea ya fue revisada."
        t = d.execute("SELECT * FROM tasks WHERE id = ?", (s["task_id"],)).fetchone()
        worker = d.execute("SELECT * FROM users WHERE id = ?", (s["user_id"],)).fetchone()
        ref_id = worker["referrer_id"]
        bp = json.loads(t["split_json"])          # porcentajes congelados al crear la campaña
        parts = compute_split(t["price"], bp, ref_id is not None)
        assert sum(parts.values()) == t["price"]
        add_ledger(worker["id"], "earn", "task_reward", parts["worker"], "submission", s["id"], f"Tarea #{t['id']}")
        if parts["referral"]:
            add_ledger(ref_id, "earn", "referral", parts["referral"], "submission", s["id"],
                       f"Comisión de invitación ({worker['username']})")
        for pool in ("company", "admins", "security", "game"):
            add_pool(pool, parts[pool], "task_share", "submission", s["id"], t["price"], bp.get(pool),
                     f"Tarea #{t['id']}" + (" (incluye 5% sin referente)" if pool == "company" and not ref_id and bp.get("referral") else ""))
        if parts.get("game"):
            import game as _game
            _game.spawn_rains(d)                      # si el Fondo del Mar llegó a $0.010, ya llueve
        d.execute(
            "UPDATE submissions SET status='approved', reviewed_at=?, reviewed_by=?, reward=?, parts_json=?, reward_seen=0"
            " WHERE id=?", (now(), admin_id, parts["worker"], json.dumps(parts), s["id"]))
        new_count = t["approved_count"] + 1
        status = t["status"]
        if new_count >= t["quantity"] and status in ("active", "paused"):
            status = "completed"
        d.execute("UPDATE tasks SET approved_count=?, status=? WHERE id=?", (new_count, status, t["id"]))
    return True, f"Aprobada: {usd(parts['worker'])} para {worker['username']}."


def reject_submission(sub_id, admin_id, reason):
    with tx() as d:
        s = d.execute("SELECT * FROM submissions WHERE id = ?", (sub_id,)).fetchone()
        if not s or s["status"] != "pending":
            return False, "Esa tarea ya fue revisada."
        t = d.execute("SELECT * FROM tasks WHERE id = ?", (s["task_id"],)).fetchone()
        d.execute("UPDATE submissions SET status='rejected', reviewed_at=?, reviewed_by=?, reject_reason=? WHERE id=?",
                  (now(), admin_id, reason, s["id"]))
        d.execute("DELETE FROM action_log WHERE submission_id = ?", (s["id"],))  # la acción no se hizo
        if t["status"] == "cancelled":  # campaña cancelada: devolvemos ese cupo al anunciante
            add_ledger(t["owner_id"], "ads", "task_refund", t["price"], "task", t["id"], f"Cupo devuelto (tarea #{t['id']})")
            d.execute("UPDATE tasks SET quantity = quantity - 1 WHERE id = ?", (t["id"],))
    return True, "Rechazada."


def cancel_task(task_id, owner_id=None):
    """Cancela una campaña y devuelve al anunciante lo que no se gastó ni está en revisión."""
    with tx() as d:
        t = d.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not t or (owner_id is not None and t["owner_id"] != owner_id):
            return False, "Campaña no encontrada."
        if t["status"] not in ("active", "paused", "review"):
            return False, "Esta campaña ya no se puede cancelar."
        pending = d.execute("SELECT COUNT(*) FROM submissions WHERE task_id=? AND status='pending'",
                            (task_id,)).fetchone()[0]
        d.execute("DELETE FROM submissions WHERE task_id=? AND status='started'", (task_id,))
        refund_slots = t["quantity"] - t["approved_count"] - pending
        refund = refund_slots * t["price"]
        if refund > 0:
            add_ledger(t["owner_id"], "ads", "task_refund", refund, "task", task_id, f"Campaña #{task_id} cancelada")
        d.execute("UPDATE tasks SET status='cancelled', quantity=? WHERE id=?",
                  (t["approved_count"] + pending, task_id))
    return True, f"Campaña cancelada. Se devolvieron {usd(refund)} a tu saldo de anuncios."


def review_task(task_id, approve, reason=""):
    """El admin aprueba o rechaza una campaña nueva antes de que salga a los trabajadores."""
    with tx() as d:
        t = d.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not t or t["status"] != "review":
            return False, "Esta campaña ya fue revisada."
        if approve:
            d.execute("UPDATE tasks SET status='active' WHERE id=?", (task_id,))
            return True, "Campaña publicada."
        add_ledger(t["owner_id"], "ads", "task_refund", t["quantity"] * t["price"], "task", task_id,
                   f"Campaña #{task_id} rechazada")
        d.execute("UPDATE tasks SET status='rejected', reject_reason=?, quantity=0 WHERE id=?", (reason, task_id))
        return True, "Campaña rechazada y dinero devuelto."


def approve_deposit(dep_id):
    """Depósito con 0 % de comisión propia: se acredita el importe completo en balance_ads."""
    with tx() as d:
        dep = d.execute("SELECT * FROM deposits WHERE id = ?", (dep_id,)).fetchone()
        if not dep or dep["status"] != "pending":
            return False, "Ese depósito ya fue procesado."
        add_ledger(dep["user_id"], "ads", "deposit", dep["amount"], "deposit", dep_id, "Depósito verificado (0% comisión)")
        d.execute("UPDATE deposits SET status='approved', reviewed_at=? WHERE id=?", (now(), dep_id))
    return True, f"Depósito acreditado: {usd(dep['amount'])}."


def reject_deposit(dep_id, reason):
    with tx() as d:
        dep = d.execute("SELECT * FROM deposits WHERE id = ?", (dep_id,)).fetchone()
        if not dep or dep["status"] != "pending":
            return False, "Ese depósito ya fue procesado."
        d.execute("UPDATE deposits SET status='rejected', reject_reason=?, reviewed_at=? WHERE id=?",
                  (reason, now(), dep_id))
    return True, "Depósito rechazado."


def pay_withdrawal(wid, txid):
    with tx() as d:
        w = d.execute("SELECT * FROM withdrawals WHERE id = ?", (wid,)).fetchone()
        if not w or w["status"] != "pending":
            return False, "Ese retiro ya fue procesado."
        d.execute("UPDATE withdrawals SET status='paid', txid=?, reviewed_at=? WHERE id=?", (txid, now(), wid))
        add_pool("network", w["fee"], "withdraw_fee", "withdrawal", wid, w["amount"], w["fee_bp"],
                 f"Comisión del retiro #{wid}")
    return True, "Retiro marcado como pagado."


def reject_withdrawal(wid, reason):
    """Si se rechaza o cancela, se devuelve el importe BRUTO completo: la comisión no se cobra."""
    with tx() as d:
        w = d.execute("SELECT * FROM withdrawals WHERE id = ?", (wid,)).fetchone()
        if not w or w["status"] != "pending":
            return False, "Ese retiro ya fue procesado."
        add_ledger(w["user_id"], "earn", "withdraw_refund", w["amount"], "withdrawal", wid, "Retiro rechazado")
        d.execute("UPDATE withdrawals SET status='rejected', reject_reason=?, reviewed_at=? WHERE id=?",
                  (reason, now(), wid))
    return True, "Retiro rechazado y saldo devuelto al usuario."


def pool_payout(pool, amount, note):
    if pool not in POOLS or pool == "game" or amount <= 0:   # el Fondo del Mar solo se paga jugando
        return False, "Datos no válidos."
    with tx() as d:
        bal = d.execute("SELECT COALESCE(SUM(amount),0) FROM pool_ledger WHERE pool=?", (pool,)).fetchone()[0]
        if amount > bal:
            return False, "El fondo no tiene tanto saldo."
        add_pool(pool, -amount, "payout", note=note or "Pago realizado")
    return True, f"Pago registrado: {usd(amount)} desde «{POOLS[pool]}»."


def save_distribution(bp_items, note, admin_id):
    """Crea una nueva versión del reparto. Debe sumar exactamente 100 %. No altera campañas existentes."""
    if not valid_distribution({k: v["bp"] for k, v in bp_items.items()}):
        return False, "El reparto debe incluir las partes obligatorias y sumar exactamente 100%."
    with tx() as d:
        d.execute("UPDATE distribution_versions SET active=0")
        cur = d.execute("INSERT INTO distribution_versions(active, note, admin_id, created_at) VALUES (1,?,?,?)",
                        (note[:200], admin_id, now()))
        for i, (k, v) in enumerate(bp_items.items()):
            d.execute("INSERT INTO distribution_items(version_id, key, label, description, bp, color, sort) VALUES (?,?,?,?,?,?,?)",
                      (cur.lastrowid, k, v["label"], v["description"], v["bp"], v["color"], i))
    return True, "Nueva versión del reparto publicada. Las campañas ya creadas conservan su reparto anterior."


def adjust_balance(user_id, bucket, amount, note):
    try:
        with tx():
            add_ledger(user_id, bucket, "admin_adjust", amount, note=note or "Ajuste del administrador")
    except sqlite3.IntegrityError:
        return False, "El saldo no puede quedar negativo."
    return True, "Saldo ajustado."

"""Panel de administración (solo usuarios con is_admin)."""
import json
import os
import re
import secrets
import sqlite3

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_from_directory, url_for
from werkzeug.security import generate_password_hash

import services
from core import (MICRO, PLATFORMS, POOLS, DEFAULT_SETTINGS, REQUIRED_PARTS, ALL_PARTS, S, S_int, add_ledger, admin_required, audit,
                  active_distribution, current_user, db, now, parse_usd, sniff_image, tx, usd, user_risk, valid_solana)

bp = Blueprint("a", __name__)

REJECT_REASONS = [
    "La captura no muestra que se haya hecho la acción",
    "La captura es de otra cuenta o de otro enlace",
    "Captura editada o falsa",
    "La acción se hizo pero se revirtió (dejó de seguir / quitó el like)",
    "Imagen ilegible o incompleta",
]


@bp.before_request
@admin_required
def _guard():
    pass


@bp.get("/")
def home():
    d = db()
    s = d.execute("""SELECT
      (SELECT COUNT(*) FROM users) users,
      (SELECT COUNT(*) FROM users WHERE created_at > :day) users_24h,
      (SELECT COUNT(*) FROM submissions WHERE status='pending') reviews,
      (SELECT COUNT(*) FROM withdrawals WHERE status='pending') wd_n,
      (SELECT COALESCE(SUM(amount),0) FROM withdrawals WHERE status='pending') wd_sum,
      (SELECT COALESCE(SUM(net),0) FROM withdrawals WHERE status='pending') wd_net,
      (SELECT COUNT(*) FROM deposits WHERE status='pending') dep_n,
      (SELECT COUNT(*) FROM tasks WHERE status='review') tasks_review,
      (SELECT COUNT(*) FROM social_accounts WHERE status='pending') acc_n,
      (SELECT COUNT(*) FROM support_messages WHERE status='open') sup_n,
      (SELECT COALESCE(SUM(balance_earn),0) FROM users) owed_earn,
      (SELECT COALESCE(SUM(balance_ads),0) FROM users) owed_ads,
      (SELECT COALESCE(SUM(amount),0) FROM withdrawals WHERE status='paid') paid_out,
      (SELECT COALESCE(SUM(amount),0) FROM deposits WHERE status='approved') deposited,
      (SELECT COUNT(*) FROM withdrawals WHERE status='pending' AND due_at < :now) overdue
    """, {"day": now() - 86400, "now": now()}).fetchone()
    bad = [r["username"] for r in d.execute("""
      SELECT u.username FROM users u WHERE
        u.balance_earn != COALESCE((SELECT SUM(amount) FROM ledger WHERE user_id=u.id AND bucket='earn'),0) OR
        u.balance_ads  != COALESCE((SELECT SUM(amount) FROM ledger WHERE user_id=u.id AND bucket='ads'),0)""")]
    pools = {p: d.execute("SELECT COALESCE(SUM(amount),0) FROM pool_ledger WHERE pool=?", (p,)).fetchone()[0] for p in POOLS}
    return render_template("admin/home.html", s=s, bad=bad, pools=pools, POOLS=POOLS)


# --- Revisión de capturas ---------------------------------------------------
@bp.get("/reviews")
def reviews():
    rows = db().execute("""
      SELECT s.*, t.platform, t.action, t.url, t.instructions, t.price, t.split_json, pc.label, u.username, u.code,
             u.created_at AS u_created,
             (SELECT COUNT(*) FROM submissions x WHERE x.user_id=u.id AND x.status='approved') u_ok,
             (SELECT COUNT(*) FROM submissions x WHERE x.user_id=u.id AND x.status='rejected') u_bad
      FROM submissions s JOIN tasks t ON t.id=s.task_id JOIN users u ON u.id=s.user_id
      LEFT JOIN price_catalog pc ON pc.platform=t.platform AND pc.action=t.action
      WHERE s.status='pending' ORDER BY s.submitted_at LIMIT 30""").fetchall()
    total = db().execute("SELECT COUNT(*) FROM submissions WHERE status='pending'").fetchone()[0]
    return render_template("admin/reviews.html", rows=rows, total=total, reasons=REJECT_REASONS)


@bp.post("/reviews/<int:sid>")
def review_do(sid):
    me = current_user()
    if request.form.get("op") == "approve":
        ok, msg = services.approve_submission(sid, me["id"])
        audit("approve_submission", sid)
    else:
        reason = (request.form.get("reason_text") or request.form.get("reason") or "").strip()[:200]
        if not reason:
            flash("Elige o escribe un motivo para rechazar.", "error")
            return redirect(url_for("a.reviews"))
        ok, msg = services.reject_submission(sid, me["id"], reason)
        audit("reject_submission", sid, reason)
    flash(msg, "ok" if ok else "error")
    return redirect(url_for("a.reviews"))


# --- Campañas ----------------------------------------------------------------
@bp.get("/tasks")
def tasks():
    status = request.args.get("status", "review")
    q = ("SELECT t.*, pc.label, u.username, u.code,"
         " (SELECT COUNT(*) FROM submissions s WHERE s.task_id=t.id AND s.status='pending') pending"
         " FROM tasks t JOIN users u ON u.id=t.owner_id LEFT JOIN price_catalog pc ON pc.platform=t.platform AND pc.action=t.action ")
    rows = (db().execute(q + "WHERE t.status=? ORDER BY t.id DESC LIMIT 100", (status,)).fetchall()
            if status != "all" else db().execute(q + "ORDER BY t.id DESC LIMIT 100").fetchall())
    return render_template("admin/tasks.html", rows=rows, status=status)


@bp.post("/tasks/<int:tid>/<op>")
def task_do(tid, op):
    if op == "approve":
        ok, msg = services.review_task(tid, True)
    elif op == "reject":
        ok, msg = services.review_task(tid, False, request.form.get("reason", "").strip()[:200] or "No cumple las normas")
    elif op == "cancel":
        ok, msg = services.cancel_task(tid)
    elif op in ("pause", "resume"):
        want, new = ("active", "paused") if op == "pause" else ("paused", "active")
        ok = db().execute("UPDATE tasks SET status=? WHERE id=? AND status=?", (new, tid, want)).rowcount > 0
        msg = "Campaña actualizada." if ok else "No se pudo cambiar el estado."
    else:
        abort(404)
    audit(f"task_{op}", tid)
    flash(msg, "ok" if ok else "error")
    return redirect(request.referrer or url_for("a.tasks"))


# --- Retiros -----------------------------------------------------------------
@bp.get("/withdrawals")
def withdrawals():
    status = request.args.get("status", "pending")
    rows = db().execute(
        "SELECT w.*, u.username, u.code FROM withdrawals w JOIN users u ON u.id=w.user_id WHERE w.status=?"
        " ORDER BY w.created_at LIMIT 100", (status,)).fetchall()
    risks = {w["user_id"]: user_risk(w["user_id"]) for w in rows} if status == "pending" else {}
    return render_template("admin/withdrawals.html", rows=rows, risks=risks, status=status, now=now())


@bp.post("/withdrawals/<int:wid>/<op>")
def withdrawal_do(wid, op):
    if op == "pay":
        ok, msg = services.pay_withdrawal(wid, request.form.get("txid", "").strip()[:100] or None)
    elif op == "reject":
        reason = request.form.get("reason", "").strip()[:200]
        if not reason:
            flash("Escribe el motivo del rechazo.", "error")
            return redirect(url_for("a.withdrawals"))
        ok, msg = services.reject_withdrawal(wid, reason)
    else:
        abort(404)
    audit(f"withdrawal_{op}", wid)
    flash(msg, "ok" if ok else "error")
    return redirect(url_for("a.withdrawals"))


# --- Depósitos ---------------------------------------------------------------
@bp.get("/deposits")
def deposits():
    status = request.args.get("status", "pending")
    rows = db().execute(
        "SELECT p.*, u.username, u.code FROM deposits p JOIN users u ON u.id=p.user_id WHERE p.status=?"
        " ORDER BY p.created_at LIMIT 100", (status,)).fetchall()
    return render_template("admin/deposits.html", rows=rows, status=status)


@bp.post("/deposits/<int:did>/<op>")
def deposit_do(did, op):
    if op == "approve":
        amt = parse_usd(request.form.get("amount"))
        if amt:  # el admin puede corregir el monto si lo que llegó a la wallet es distinto
            db().execute("UPDATE deposits SET amount=? WHERE id=? AND status='pending'", (amt, did))
        ok, msg = services.approve_deposit(did)
    elif op == "reject":
        ok, msg = services.reject_deposit(did, request.form.get("reason", "").strip()[:200] or "No se encontró la transacción")
    else:
        abort(404)
    audit(f"deposit_{op}", did)
    flash(msg, "ok" if ok else "error")
    return redirect(url_for("a.deposits"))


# --- Usuarios ----------------------------------------------------------------
@bp.get("/users")
def users():
    q = request.args.get("q", "").strip()
    like = f"%{q}%"
    rows = db().execute(
        "SELECT u.*, (SELECT COUNT(*) FROM submissions s WHERE s.user_id=u.id AND s.status='approved') ok,"
        " (SELECT COUNT(*) FROM submissions s WHERE s.user_id=u.id AND s.status='rejected') bad FROM users u"
        " WHERE (? = '' OR u.username LIKE ? OR u.code LIKE ? OR u.wallet LIKE ?) ORDER BY u.id DESC LIMIT 100",
        (q, like, like.upper() if len(q) <= 8 else like, like)).fetchall()
    return render_template("admin/users.html", rows=rows, q=q)


@bp.get("/users/<int:uid>")
def user_detail(uid):
    d = db()
    u = d.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not u:
        abort(404)
    return render_template(
        "admin/user.html", u=u, risk=user_risk(uid),
        socials=d.execute("SELECT * FROM social_accounts WHERE user_id=?", (uid,)).fetchall(),
        ledger=d.execute("SELECT * FROM ledger WHERE user_id=? ORDER BY id DESC LIMIT 40", (uid,)).fetchall(),
        withdrawals=d.execute("SELECT * FROM withdrawals WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,)).fetchall(),
        same_ip=d.execute("SELECT id, username, code FROM users WHERE id != ? AND (signup_ip IN (?,?) OR last_ip IN (?,?))",
                          (uid, u["signup_ip"], u["last_ip"], u["signup_ip"], u["last_ip"])).fetchall(),
        referrer=d.execute("SELECT username, code FROM users WHERE id=?", (u["referrer_id"],)).fetchone()
        if u["referrer_id"] else None,
        referred=d.execute("SELECT COUNT(*) FROM users WHERE referrer_id=?", (uid,)).fetchone()[0],
    )


@bp.post("/users/<int:uid>/<op>")
def user_do(uid, op):
    me = current_user()
    d = db()
    u = d.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not u:
        abort(404)
    if op == "ban":
        if u["is_admin"]:
            flash("No puedes suspender a un administrador.", "error")
        else:
            d.execute("UPDATE users SET is_banned=1, ban_reason=? WHERE id=?",
                      (request.form.get("reason", "").strip()[:200] or None, uid))
            flash("Usuario suspendido.", "ok")
    elif op == "unban":
        d.execute("UPDATE users SET is_banned=0, ban_reason=NULL WHERE id=?", (uid,))
        flash("Usuario reactivado.", "ok")
    elif op == "adjust":
        amount = parse_usd(request.form.get("amount"))
        sign = -1 if request.form.get("sign") == "minus" else 1
        bucket = "ads" if request.form.get("bucket") == "ads" else "earn"
        if not amount:
            flash("Monto no válido.", "error")
        else:
            ok, msg = services.adjust_balance(uid, bucket, sign * amount, request.form.get("note", "").strip()[:150])
            flash(msg, "ok" if ok else "error")
            audit("adjust_balance", uid, f"{bucket} {sign * amount}")
    elif op == "reset_password":
        temp = secrets.token_urlsafe(9)
        d.execute("UPDATE users SET pw_hash=? WHERE id=?", (generate_password_hash(temp), uid))
        flash(f"Contraseña temporal para {u['username']}: {temp}  (cópiala ahora; no se vuelve a mostrar)", "ok")
    elif op == "unlink":
        d.execute("DELETE FROM social_accounts WHERE user_id=? AND platform=?", (uid, request.form.get("platform", "")))
        flash("Cuenta social desvinculada.", "ok")
    elif op == "clear_wallet":
        d.execute("UPDATE users SET wallet=NULL, wallet_net=NULL WHERE id=?", (uid,))
        flash("Wallet eliminada.", "ok")
    else:
        abort(404)
    audit(f"user_{op}", uid)
    return redirect(url_for("a.user_detail", uid=uid))


# --- Ajustes -----------------------------------------------------------------
def _int(lo, hi):
    def check(v):
        try:
            n = int(v)
        except ValueError:
            raise ValueError("debe ser un número entero")
        if not lo <= n <= hi:
            raise ValueError(f"debe estar entre {lo} y {hi}")
        return str(n)
    return check


def _money(v):
    if parse_usd(v) is None:
        raise ValueError("monto no válido")
    return v.strip().replace(",", ".")


def _wallet_any(v):
    v = v.strip()
    if v and not (valid_solana(v) or re.fullmatch(r"0x[0-9a-fA-F]{40}", v)):
        raise ValueError("dirección no válida")
    return v


def _url(v):
    v = v.strip()
    if v and not re.fullmatch(r"https://[^\s]{4,200}", v):
        raise ValueError("debe empezar por https://")
    return v


def _text(n):
    def check(v):
        v = v.strip()
        if not 1 <= len(v) <= n:
            raise ValueError(f"entre 1 y {n} caracteres")
        return v
    return check


SETTING_FIELDS = {
    "site_name": ("Nombre de la web", _text(30)),
    "withdraw_fee_bp": ("Comisión de retiro (puntos básicos: 1000 = 10%)", _int(0, 5000)),
    "min_withdraw": ("Retiro mínimo (USD)", _money),
    "min_deposit": ("Depósito mínimo (USD)", _money),
    "banner_price_day": ("Precio del banner por 24 h (USD)", _money),
    "daily_limit_social": ("Tareas por día en cada red social", _int(1, 200)),
    "daily_limit_web": ("Visitas web por día", _int(1, 500)),
    "max_accounts_per_ip": ("Cuentas máximas por conexión (0 = sin límite)", _int(0, 50)),
    "min_task_seconds": ("Segundos mínimos para enviar la captura", _int(0, 300)),
    "claim_minutes": ("Minutos para completar una tarea iniciada", _int(5, 240)),
    "deposit_wallet_sol": ("Wallet de depósitos · Solana (USDT)", _wallet_any),
    "deposit_wallet_bsc": ("Wallet de depósitos · BNB Smart Chain (USDT)", _wallet_any),
    "community_group_url": ("Enlace del grupo de la comunidad", _url),
    "community_channel_url": ("Enlace del canal oficial", _url),
    "game_min_tasks": ("Juego: tareas aprobadas necesarias para cobrar cofres (0 = ninguna)", _int(0, 1000)),
    "tz_offset": ("Zona horaria (horas respecto a UTC)", _int(-12, 14)),
}


@bp.route("/settings", methods=["GET", "POST"])
def settings_page():
    if request.method == "POST":
        new, errors = {}, []
        for key, (label, check) in SETTING_FIELDS.items():
            try:
                new[key] = check(request.form.get(key, ""))
            except ValueError as e:
                errors.append(f"{label}: {e}")
        new["tasks_need_approval"] = "1" if request.form.get("tasks_need_approval") else "0"
        new["registration_open"] = "1" if request.form.get("registration_open") else "0"
        new["game_enabled"] = "1" if request.form.get("game_enabled") else "0"
        new["require_verified_accounts"] = "1" if request.form.get("require_verified_accounts") else "0"
        if errors:
            for e in errors:
                flash(e, "error")
        else:
            with tx() as d:
                for k, v in new.items():
                    d.execute("INSERT INTO settings(key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                              (k, v))
            audit("settings", "", str(new))
            flash("Ajustes guardados. Las solicitudes y campañas ya creadas conservan sus condiciones.", "ok")
            return redirect(url_for("a.settings_page"))
    from core import settings as all_settings
    tg = bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))
    from core import turnstile_enabled
    return render_template("admin/settings.html", s=all_settings(), fields=SETTING_FIELDS, tg=tg, ts=turnstile_enabled())


# --- Verificación de cuentas sociales ------------------------------------------
@bp.get("/accounts")
def accounts():
    status = request.args.get("status", "pending")
    rows = db().execute(
        "SELECT a.*, u.username, u.code, u.created_at u_created FROM social_accounts a JOIN users u ON u.id=a.user_id"
        " WHERE a.status=? ORDER BY a.created_at LIMIT 100", (status,)).fetchall()
    return render_template("admin/accounts.html", rows=rows, status=status)


@bp.post("/accounts/<int:aid>/<op>")
def account_do(aid, op):
    if op not in ("verify", "reject"):
        abort(404)
    note = request.form.get("note", "").strip()[:200]
    if op == "reject" and not note:
        flash("Escribe el motivo del rechazo (antigüedad, foto de perfil o menos de 3 publicaciones).", "error")
        return redirect(url_for("a.accounts"))
    db().execute("UPDATE social_accounts SET status=?, review_note=?, reviewed_at=? WHERE id=?",
                 ("verified" if op == "verify" else "rejected", note or None, now(), aid))
    audit(f"account_{op}", aid, note)
    flash("Cuenta verificada." if op == "verify" else "Cuenta rechazada.", "ok")
    return redirect(url_for("a.accounts"))


# --- Precios (con historial) -----------------------------------------------------
@bp.route("/prices", methods=["GET", "POST"])
def prices():
    me = current_user()
    if request.method == "POST":
        changed, errors = 0, []
        with tx() as d:
            for r in d.execute("SELECT * FROM price_catalog").fetchall():
                k = f"{r['platform']}__{r['action']}"
                if f"price__{k}" not in request.form:
                    continue
                newp = parse_usd(request.form.get(f"price__{k}"))
                newa = 1 if request.form.get(f"active__{k}") else 0
                if not newp:
                    errors.append(f"Precio no válido en {PLATFORMS[r['platform']]['name']} · {r['label']}")
                    continue
                label = request.form.get(f"label__{k}", r["label"]).strip()[:60] or r["label"]
                if newp != r["price"] or newa != r["active"] or label != r["label"]:
                    d.execute("UPDATE price_catalog SET price=?, active=?, label=? WHERE platform=? AND action=?",
                              (newp, newa, label, r["platform"], r["action"]))
                    d.execute("INSERT INTO price_history(platform, action, old_price, new_price, old_active, new_active,"
                              " admin_id, created_at) VALUES (?,?,?,?,?,?,?,?)",
                              (r["platform"], r["action"], r["price"], newp, r["active"], newa, me["id"], now()))
                    changed += 1
        for e in errors:
            flash(e, "error")
        if changed:
            audit("prices", "", f"{changed} cambios")
            flash(f"{changed} precio(s) actualizados. Las campañas ya creadas conservan su precio.", "ok")
        return redirect(url_for("a.prices"))
    rows = db().execute("SELECT * FROM price_catalog ORDER BY sort").fetchall()
    hist = db().execute("SELECT h.*, u.username FROM price_history h LEFT JOIN users u ON u.id=h.admin_id ORDER BY h.id DESC LIMIT 30").fetchall()
    return render_template("admin/prices.html", rows=rows, hist=hist)


# --- Reparto del tesoro (versiones) ----------------------------------------------
@bp.route("/distribution", methods=["GET", "POST"])
def distribution():
    me = current_user()
    cur = active_distribution()
    if request.method == "POST":
        items, total = {}, 0
        for old in (cur or []):
            pass
        base = {i["key"]: i for i in cur} if cur else {}
        from core import DIST_SEED
        seed = {k: (lbl, d, c) for k, lbl, d, bp, c in DIST_SEED}
        for key in ALL_PARTS:
            try:
                pct = round(float(request.form.get(f"pct__{key}", "0") or "0".replace(",", ".")) * 100)
            except ValueError:
                pct = -1
            if pct < 0:
                flash("Porcentaje no válido.", "error")
                return redirect(url_for("a.distribution"))
            lbl, desc, color = (base[key]["label"], base[key]["description"], base[key]["color"]) if key in base else seed[key]
            items[key] = {"bp": pct, "label": lbl, "description": desc, "color": color}
            total += pct
        if total != 10_000:
            flash(f"Los porcentajes suman {total / 100:g}%. Deben sumar exactamente 100%.", "error")
            return redirect(url_for("a.distribution"))
        ok, msg = services.save_distribution(items, request.form.get("note", "").strip() or "Cambio del administrador", me["id"])
        audit("distribution", "", json.dumps({k: v["bp"] for k, v in items.items()}))
        flash(msg, "ok" if ok else "error")
        return redirect(url_for("a.distribution"))
    versions = db().execute("SELECT v.*, u.username FROM distribution_versions v LEFT JOIN users u ON u.id=v.admin_id ORDER BY v.id DESC LIMIT 15").fetchall()
    vitems = {v["id"]: db().execute("SELECT key, bp FROM distribution_items WHERE version_id=? ORDER BY sort", (v["id"],)).fetchall() for v in versions}
    return render_template("admin/distribution.html", cur=cur, versions=versions, vitems=vitems)


# --- Redes oficiales ---------------------------------------------------------------
@bp.route("/links", methods=["GET", "POST"])
def links():
    if request.method == "POST":
        op = request.form.get("op")
        url = request.form.get("url", "").strip()
        if url and not re.fullmatch(r"https://[^\s]{4,200}", url):
            flash("La URL debe empezar por https://", "error")
            return redirect(url_for("a.links"))
        if op == "add":
            key = request.form.get("key", "").strip().lower()
            name = request.form.get("name", "").strip()[:30]
            if not key or not name:
                flash("Indica la red y el nombre.", "error")
            else:
                db().execute("INSERT INTO social_links(key, name, description, url, active, sort) VALUES (?,?,?,?,1,"
                             "(SELECT COALESCE(MAX(sort),0)+1 FROM social_links))",
                             (key[:20], name, request.form.get("description", "").strip()[:200], url))
                flash("Red añadida.", "ok")
        elif op == "save":
            db().execute("UPDATE social_links SET name=?, description=?, url=?, active=?, sort=? WHERE id=?",
                         (request.form.get("name", "").strip()[:30], request.form.get("description", "").strip()[:200], url,
                          1 if request.form.get("active") else 0, int(request.form.get("sort") or 0), int(request.form.get("id"))))
            flash("Red guardada.", "ok")
        elif op == "delete":
            db().execute("DELETE FROM social_links WHERE id=?", (int(request.form.get("id")),))
            flash("Red eliminada.", "ok")
        audit("links", op)
        return redirect(url_for("a.links"))
    rows = db().execute("SELECT * FROM social_links ORDER BY sort, id").fetchall()
    return render_template("admin/links.html", rows=rows)


# --- Tripulación ---------------------------------------------------------------------
def _save_crew_photo(f):
    data = f.read(5 * 1024 * 1024 + 1) if f else b""
    if not data:
        return None
    ext = sniff_image(data)
    if not ext or len(data) > 5 * 1024 * 1024:
        raise ValueError("La foto debe ser PNG, JPG o WEBP de máximo 5 MB.")
    name = f"crew_{secrets.token_hex(8)}.{ext}"
    with open(os.path.join(current_app.config["UPLOAD_DIR"], name), "wb") as out:
        out.write(data)
    return name


@bp.route("/crew", methods=["GET", "POST"])
def crew():
    if request.method == "POST":
        op = request.form.get("op")
        try:
            if op in ("add", "save"):
                photo = _save_crew_photo(request.files.get("photo"))
                vals = (int(request.form.get("rank_id")), request.form.get("name", "").strip()[:60],
                        request.form.get("role", "").strip()[:60], request.form.get("bio", "").strip()[:300],
                        1 if request.form.get("active") else 0, int(request.form.get("sort") or 0))
                if not vals[1]:
                    raise ValueError("El nombre es obligatorio.")
                if op == "add":
                    db().execute("INSERT INTO crew_members(rank_id, name, role, bio, photo_file, active, sort, joined_at)"
                                 " VALUES (?,?,?,?,?,?,?,?)", (vals[0], vals[1], vals[2], vals[3], photo, vals[4], vals[5], now()))
                else:
                    mid = int(request.form.get("id"))
                    db().execute("UPDATE crew_members SET rank_id=?, name=?, role=?, bio=?, active=?, sort=? WHERE id=?", vals + (mid,))
                    if photo:
                        db().execute("UPDATE crew_members SET photo_file=? WHERE id=?", (photo, mid))
                flash("Miembro guardado.", "ok")
            elif op == "delete":
                db().execute("DELETE FROM crew_members WHERE id=?", (int(request.form.get("id")),))
                flash("Miembro eliminado.", "ok")
            elif op == "add_rank":
                name = request.form.get("name", "").strip()[:30]
                color = request.form.get("color", "#00E5FF")
                if not name or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                    raise ValueError("Nombre o color no válido.")
                db().execute("INSERT INTO crew_ranks(key, name, color, frame_file, sort) VALUES (?,?,?,?,"
                             "(SELECT COALESCE(MAX(sort),0)+1 FROM crew_ranks))",
                             (re.sub(r"[^a-z0-9]", "", name.lower()) or secrets.token_hex(3), name, color, None))
                flash("Rango creado.", "ok")
        except (ValueError, sqlite3.IntegrityError) as e:
            flash(str(e) if isinstance(e, ValueError) else "Ya existe un rango con ese nombre.", "error")
        audit("crew", op)
        return redirect(url_for("a.crew"))
    members = db().execute("SELECT m.*, r.name rname FROM crew_members m JOIN crew_ranks r ON r.id=m.rank_id ORDER BY r.sort, m.sort").fetchall()
    ranks = db().execute("SELECT * FROM crew_ranks ORDER BY sort").fetchall()
    return render_template("admin/crew.html", members=members, ranks=ranks)


# --- Fondos internos ------------------------------------------------------------------
@bp.route("/pools", methods=["GET", "POST"])
def pools():
    if request.method == "POST":
        amount = parse_usd(request.form.get("amount"))
        ok, msg = services.pool_payout(request.form.get("pool", ""), amount or 0, request.form.get("note", "").strip()[:150])
        audit("pool_payout", request.form.get("pool"), str(amount))
        flash(msg, "ok" if ok else "error")
        return redirect(url_for("a.pools"))
    bal = {p: db().execute("SELECT COALESCE(SUM(amount),0) FROM pool_ledger WHERE pool=?", (p,)).fetchone()[0] for p in POOLS}
    rows = db().execute("SELECT * FROM pool_ledger ORDER BY id DESC LIMIT 80").fetchall()
    return render_template("admin/pools.html", bal=bal, rows=rows, POOLS=POOLS)


# --- Soporte -----------------------------------------------------------------------------
@bp.route("/support", methods=["GET", "POST"])
def support_inbox():
    if request.method == "POST":
        db().execute("UPDATE support_messages SET status=? WHERE id=?",
                     ("closed" if request.form.get("op") == "close" else "open", int(request.form.get("id"))))
        return redirect(url_for("a.support_inbox"))
    rows = db().execute("SELECT * FROM support_messages ORDER BY status, id DESC LIMIT 100").fetchall()
    return render_template("admin/support.html", rows=rows)


@bp.get("/audit")
def audit_log():
    rows = db().execute(
        "SELECT a.*, u.username FROM audit a LEFT JOIN users u ON u.id=a.admin_id ORDER BY a.id DESC LIMIT 200").fetchall()
    return render_template("admin/audit.html", rows=rows)

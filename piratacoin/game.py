"""Ciber-Pirata: Mar de Comisiones — lógica del servidor (fuente de verdad del dinero real).

El navegador solo dibuja. Todo lo que cuesta dinero pasa por aquí, dentro de tx():
  * El Fondo del Mar (pool 'game') crece con el 5 % de cada tarea aprobada.
  * Al llegar a $0.010 el servidor reserva el dinero y crea una lluvia de 10 cofres reales de $0.001.
  * Un cofre solo lo puede reclamar UN jugador (el primero). Queda "en bodega" (held).
  * Pasados 45 s del último cofre, el jugador atraca y cobra: la bodega pasa a su cartera de ganancias.
  * Si le hunden el barco, la bodega vuelve al Fondo del Mar (y caerá en otra lluvia).
  * Cofres no reclamados en 240 s vuelven al Fondo del Mar.
"""
import json
import random

from flask import Blueprint, jsonify, render_template, request

import core
from core import (GAME_CHEST_MICROS, GAME_HOT_SECONDS, GAME_RAIN_CHESTS, GAME_RAIN_MICROS, GAME_RAIN_SECONDS, S, S_int,
                  add_ledger, add_pool, client_ip, current_user, db, login_required, now, rate_ok, tx)

bp = Blueprint("g", __name__)
_rng = random.SystemRandom()
WORLD = 4000
STALE_HELD_SECONDS = 600     # bodega olvidada (cerró la pestaña): se cobra sola, nunca se pierde en silencio


def fund_micros(d):
    return d.execute("SELECT COALESCE(SUM(amount),0) FROM pool_ledger WHERE pool='game'").fetchone()[0]


def spawn_rains(d):
    """Dentro de una transacción: crea las lluvias que el fondo ya pague. Devuelve cuántas."""
    n = 0
    while fund_micros(d) >= GAME_RAIN_MICROS:
        t = now()
        decoys = [[_rng.randint(250, WORLD - 250), _rng.randint(250, WORLD - 250)] for _ in range(GAME_RAIN_CHESTS * 3)]
        cur = d.execute("INSERT INTO game_rains(created_at, expires_at, decoys) VALUES (?,?,?)",
                        (t, t + GAME_RAIN_SECONDS, json.dumps(decoys)))
        rid = cur.lastrowid
        add_pool("game", -GAME_RAIN_MICROS, "rain_reserve", "game_rain", rid, note=f"Lluvia #{rid}")
        for _ in range(GAME_RAIN_CHESTS):
            d.execute("INSERT INTO game_chests(rain_id, x, y, micros) VALUES (?,?,?,?)",
                      (rid, _rng.randint(250, WORLD - 250), _rng.randint(250, WORLD - 250), GAME_CHEST_MICROS))
        n += 1
    return n


def _housekeeping(d):
    """Cofres caducados vuelven al fondo; bodegas olvidadas se cobran."""
    t = now()
    exp = d.execute("SELECT c.id, c.micros, c.rain_id FROM game_chests c JOIN game_rains r ON r.id=c.rain_id"
                    " WHERE c.status='open' AND r.expires_at <= ?", (t,)).fetchall()
    for c in exp:
        d.execute("UPDATE game_chests SET status='expired', settled_at=? WHERE id=? AND status='open'", (t, c["id"]))
        add_pool("game", c["micros"], "chest_expired", "game_rain", c["rain_id"], note="Cofre sin reclamar")
    for c in d.execute("SELECT id, user_id, micros FROM game_chests WHERE status='held' AND claimed_at <= ?",
                       (t - STALE_HELD_SECONDS,)).fetchall():
        d.execute("UPDATE game_chests SET status='paid', settled_at=? WHERE id=? AND status='held'", (t, c["id"]))
        add_ledger(c["user_id"], "earn", "game", c["micros"], "game_chest", c["id"], "Botín del Mar (cobro automático)")
    return len(exp)


def _needs_work(d):
    t = now()
    if fund_micros(d) >= GAME_RAIN_MICROS:
        return True
    if d.execute("SELECT 1 FROM game_chests c JOIN game_rains r ON r.id=c.rain_id WHERE c.status='open' AND r.expires_at<=? LIMIT 1", (t,)).fetchone():
        return True
    return bool(d.execute("SELECT 1 FROM game_chests WHERE status='held' AND claimed_at<=? LIMIT 1", (t - STALE_HELD_SECONDS,)).fetchone())


def _eligibility(u):
    need = S_int("game_min_tasks")
    if need <= 0:
        return True, ""
    done = db().execute("SELECT COUNT(*) FROM submissions WHERE user_id=? AND status='approved'", (u["id"],)).fetchone()[0]
    if done >= need:
        return True, ""
    return False, f"Para cobrar cofres necesitas {need} tarea(s) aprobada(s). Llevas {done}."


def _held(d, uid):
    r = d.execute("SELECT COALESCE(SUM(micros),0) m, MAX(claimed_at) last FROM game_chests WHERE status='held' AND user_id=?",
                  (uid,)).fetchone()
    return r["m"], r["last"]


def _json_err(msg, code=400):
    return jsonify(ok=False, error=msg), code


def _user_or_401():
    u = current_user()
    if not u:
        return None
    return u


def build_state(uid):
    d = db()
    if _needs_work(d):
        with tx() as t:
            _housekeeping(t)
            spawn_rains(t)
    t = now()
    rains = []
    for r in d.execute("SELECT * FROM game_rains WHERE expires_at > ? ORDER BY id", (t,)).fetchall():
        chests = [{"sid": c["id"], "x": c["x"], "y": c["y"]}
                  for c in d.execute("SELECT id,x,y FROM game_chests WHERE rain_id=? AND status='open'", (r["id"],))]
        if chests:
            rains.append({"id": r["id"], "age": t - r["created_at"], "left": r["expires_at"] - t,
                          "decoys": json.loads(r["decoys"]), "chests": chests})
    u = d.execute("SELECT balance_earn FROM users WHERE id=?", (uid,)).fetchone()
    held, last = _held(d, uid)
    return {"ok": True, "wallet": u["balance_earn"], "fund": fund_micros(d), "threshold": GAME_RAIN_MICROS,
            "held": held, "hot_left": max(0, GAME_HOT_SECONDS - (t - last)) if last else 0,
            "min_withdraw": core.S_usd("min_withdraw"), "rains": rains}


@bp.get("/juego")
@login_required
def play():
    if S("game_enabled") != "1":
        return render_template("game_closed.html"), 200
    return render_template("game.html")


@bp.get("/api/game/state")
def api_state():
    u = _user_or_401()
    if not u:
        return _json_err("Inicia sesión para jugar.", 401)
    if S("game_enabled") != "1":
        return _json_err("El juego está cerrado por ahora.", 403)
    if not rate_ok(f"gstate:{u['id']}", 120, 60):
        return _json_err("Demasiadas consultas.", 429)
    return jsonify(build_state(u["id"]))


@bp.post("/api/game/claim")
def api_claim():
    u = _user_or_401()
    if not u:
        return _json_err("Inicia sesión para jugar.", 401)
    if S("game_enabled") != "1":
        return _json_err("El juego está cerrado por ahora.", 403)
    if not rate_ok(f"gclaim:{u['id']}", 40, 60):
        return _json_err("Vas demasiado rápido. Respira, pirata.", 429)
    try:
        sid = int(request.form.get("sid", ""))
    except ValueError:
        return _json_err("Cofre no válido.")
    ok, why = _eligibility(u)
    if not ok:
        return _json_err(why, 403)
    with tx() as d:
        c = d.execute("SELECT c.*, r.expires_at FROM game_chests c JOIN game_rains r ON r.id=c.rain_id WHERE c.id=?", (sid,)).fetchone()
        if not c:
            return _json_err("Ese cofre no existe.")
        if c["status"] != "open" or c["expires_at"] <= now():
            return jsonify(ok=True, taken=True)          # otro pirata llegó antes (o caducó)
        d.execute("UPDATE game_chests SET status='held', user_id=?, claimed_at=? WHERE id=? AND status='open'",
                  (u["id"], now(), sid))
        held, last = _held(d, u["id"])
    return jsonify(ok=True, taken=False, micros=c["micros"], held=held, hot_left=GAME_HOT_SECONDS)


@bp.post("/api/game/deposit")
def api_deposit():
    u = _user_or_401()
    if not u:
        return _json_err("Inicia sesión para jugar.", 401)
    if not rate_ok(f"gdep:{u['id']}", 30, 60):
        return _json_err("Demasiados intentos.", 429)
    with tx() as d:
        held, last = _held(d, u["id"])
        if held <= 0:
            return jsonify(ok=True, deposited=0)
        if now() - last < GAME_HOT_SECONDS - 2:         # 2 s de margen por latencia
            return jsonify(ok=False, hot=True, hot_left=GAME_HOT_SECONDS - (now() - last), held=held)
        rows = d.execute("SELECT id, micros FROM game_chests WHERE status='held' AND user_id=?", (u["id"],)).fetchall()
        for c in rows:
            d.execute("UPDATE game_chests SET status='paid', settled_at=? WHERE id=?", (now(), c["id"]))
            add_ledger(u["id"], "earn", "game", c["micros"], "game_chest", c["id"], "Botín del Mar de Comisiones")
        wallet = d.execute("SELECT balance_earn FROM users WHERE id=?", (u["id"],)).fetchone()[0]
    return jsonify(ok=True, deposited=held, wallet=wallet)


@bp.post("/api/game/lost")
def api_lost():
    """Hundieron el barco del jugador: su bodega vuelve al Fondo del Mar."""
    u = _user_or_401()
    if not u:
        return _json_err("Inicia sesión para jugar.", 401)
    if not rate_ok(f"glost:{u['id']}", 30, 60):
        return _json_err("Demasiados intentos.", 429)
    with tx() as d:
        lost = 0
        for c in d.execute("SELECT id, micros FROM game_chests WHERE status='held' AND user_id=?", (u["id"],)).fetchall():
            d.execute("UPDATE game_chests SET status='lost', settled_at=? WHERE id=?", (now(), c["id"]))
            add_pool("game", c["micros"], "chest_lost", "game_chest", c["id"], note=f"Barco hundido ({u['username']})")
            lost += c["micros"]
    return jsonify(ok=True, lost=lost)

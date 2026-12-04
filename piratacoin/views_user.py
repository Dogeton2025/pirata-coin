"""Rutas de usuarios (trabajadores y anunciantes son la misma cuenta)."""
import os
import re
import secrets
import sqlite3

from flask import (Blueprint, abort, current_app, flash, redirect, render_template, request,
                   send_from_directory, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import hashlib
import json

import services
from core import (sol_price_usd, DEPOSIT_NETWORKS, NEEDS_ACCOUNT, PLATFORMS, SOCIAL, S, S_int, S_usd, active_distribution, add_ledger,
                  captcha_issue, captcha_ok, captcha_svg, catalog, catalog_row, clean_handle, client_ip,
                  compute_split, current_user, day_start, db, level_info, login_required, new_user_code, normalize_email,
                  normalize_url, notify_admin, now, parse_usd, rate_add, rate_count, rate_ok, safe_next,
                  sniff_image, tx, usd, user_risk, valid_solana, valid_username, withdraw_fee, MICRO)

bp = Blueprint("u", __name__)
_DUMMY_HASH = generate_password_hash("no-existe-este-usuario")


# ----------------------------------------------------------------------------
# Públicas
# ----------------------------------------------------------------------------
def _remember_ref():
    if request.args.get("ref"):
        session["ref"] = request.args["ref"][:20]


@bp.get("/")
def index():
    _remember_ref()
    d = db()
    dist = active_distribution()
    ranks = {r["id"]: r for r in d.execute("SELECT * FROM crew_ranks")}
    crew = d.execute("SELECT m.*, r.key rkey, r.name rname, r.color, r.frame_file, r.sort rsort FROM crew_members m"
                     " JOIN crew_ranks r ON r.id=m.rank_id WHERE m.active=1 ORDER BY r.sort, m.sort").fetchall()
    links = d.execute("SELECT * FROM social_links WHERE active=1 ORDER BY sort, id").fetchall()
    cat = catalog()
    captain = next((c for c in crew if c["rkey"] == "capitan"), None)
    others = [c for c in crew if c is not captain]
    dist_json = json.dumps([{"key": i["key"], "label": i["label"], "desc": i["description"], "bp": i["bp"], "color": i["color"]}
                            for i in dist]).replace("<", "\\u003c")
    return render_template("index.html", cat=cat, dist=dist, dist_json=dist_json, crew=crew, captain=captain, others=others, links=links,
                           group_url=S("community_group_url"), channel_url=S("community_channel_url"),
                           n_actions=sum(len(v) for v in cat.values()), n_nets=sum(1 for v in cat.values() if v),
                           banner_price=S_usd("banner_price_day"))


@bp.get("/terms")
def terms():
    return render_template("legal.html", kind="terms", fee=S_int("withdraw_fee_bp") / 100, minw=S_usd("min_withdraw"),
                           daily=S_int("daily_limit_social"), dist=active_distribution())


@bp.get("/privacy")
def privacy():
    return render_template("legal.html", kind="privacy")


@bp.get("/crew-photo/<name>")
def crew_photo(name):
    if not re.fullmatch(r"crew_[0-9a-f]{16}\.(png|jpg|webp)", name):
        abort(404)
    resp = send_from_directory(current_app.config["UPLOAD_DIR"], name)
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@bp.get("/captcha/new")
def captcha_new():
    cid = captcha_issue()
    return {"id": cid, "src": url_for("u.captcha_img", cid=cid)}


@bp.get("/captcha/<cid>.svg")
def captcha_img(cid):
    svg = captcha_svg(cid)
    if not svg:
        abort(404)
    resp = current_app.response_class(svg, mimetype="image/svg+xml")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.post("/support")
def support():
    email, _ = normalize_email(request.form.get("email"))
    msg = request.form.get("message", "").strip()[:2000]
    topic = request.form.get("topic", "")[:60]
    if request.form.get("website"):
        abort(400)
    if not rate_ok(f"support:{client_ip()}", 5, 3600):
        abort(429, "Has enviado varios mensajes seguidos. Espera un poco.")
    if not email or len(msg) < 10:
        flash("Escribe un correo válido y un mensaje de al menos 10 caracteres.", "error")
        return redirect(request.referrer or url_for("u.index"))
    u = current_user()
    db().execute("INSERT INTO support_messages(user_id, email, topic, message, created_at) VALUES (?,?,?,?,?)",
                 (u["id"] if u else None, email, topic, msg, now()))
    notify_admin(f"🛟 Soporte: {topic}\nDe: {email}\n{msg[:300]}\nPanel: {request.host_url}admin/support")
    flash("Se le respondera desde el equipo de soporte en cuanto sea posible. Espere respuesta.", "ok")
    return redirect(request.referrer or url_for("u.index"))


def _find_referrer(code):
    code = (code or "").strip()
    if not code:
        return None
    return db().execute("SELECT id FROM users WHERE code = ? OR username = ?", (code.upper(), code)).fetchone()


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user():
        return redirect(url_for("u.dashboard"))
    _remember_ref()
    if S("registration_open") != "1":
        return render_template("auth.html", tab="register", closed=True)
    ref_code = session.get("ref", "")
    if request.method == "POST":
        ip = client_ip()
        if request.form.get("website"):  # campo trampa para bots
            abort(400)
        if not rate_ok(f"reg:{ip}", 10, 3600):
            abort(429, "Demasiados registros desde tu conexión. Inténtalo más tarde.")
        username = request.form.get("username", "").strip()
        name = request.form.get("name", "").strip()[:60] or username
        email, email_key = normalize_email(request.form.get("email"))
        pw, pw2 = request.form.get("password", ""), request.form.get("password2", "")
        ref_code = request.form.get("ref", "").strip() or ref_code
        errors = []
        if not captcha_ok(request.form):
            errors.append("El CAPTCHA no es correcto. Inténtalo con el código nuevo.")
        if not valid_username(username):
            errors.append("El usuario debe tener 3-20 caracteres: letras, números o guion bajo.")
        if not email:
            errors.append("Escribe un correo válido.")
        if len(pw) < 8:
            errors.append("La contraseña debe tener al menos 8 caracteres.")
        elif pw.lower() == username.lower():
            errors.append("La contraseña no puede ser igual al usuario.")
        if pw != pw2:
            errors.append("Las contraseñas no coinciden.")
        if not request.form.get("accept"):
            errors.append("Debes aceptar los Términos y la Política de privacidad.")
        max_ip = S_int("max_accounts_per_ip")
        if max_ip and db().execute("SELECT COUNT(*) FROM users WHERE signup_ip=?", (ip,)).fetchone()[0] >= max_ip:
            errors.append("Ya hay demasiadas cuentas creadas desde tu conexión.")
        if not errors:
            ref = _find_referrer(ref_code)
            try:
                with tx() as d:
                    d.execute(
                        "INSERT INTO users(code, username, display_name, email, email_key, pw_hash, referrer_id,"
                        " signup_ip, last_ip, created_at, last_login_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (new_user_code(), username, name, email, email_key, generate_password_hash(pw),
                         ref["id"] if ref else None, ip, ip, now(), now()))
                    uid = d.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()["id"]
            except sqlite3.IntegrityError as exc:
                if "email_key" in str(exc):
                    errors.append("Ya existe una cuenta con este correo. Solo se permite una cuenta por correo: inicia sesión.")
                else:
                    errors.append("Ese nombre de usuario ya está en uso.")
            else:
                session.clear()
                session["uid"] = uid
                session.permanent = True
                flash("¡Cuenta creada! Vincula tu red social para empezar a completar misiones.", "ok")
                return redirect(url_for("u.profile"))
        for e in errors:
            flash(e, "error")
    return render_template("auth.html", tab="register", closed=False, ref=ref_code, form=request.form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("u.dashboard"))
    if request.method == "POST":
        ip, name = client_ip(), request.form.get("email", "").strip().lower()
        if rate_count(f"lf:ip:{ip}", 900) >= 15 or rate_count(f"lf:u:{name}", 900) >= 5:
            flash("Demasiados intentos fallidos. Espera 15 minutos.", "error")
            return render_template("auth.html", tab="login"), 429
        if not captcha_ok(request.form):
            flash("El CAPTCHA no es correcto. Inténtalo con el código nuevo.", "error")
            return render_template("auth.html", tab="login")
        _, key = normalize_email(name)
        u = db().execute("SELECT * FROM users WHERE email_key = ? OR username = ?", (key or "-", name)).fetchone()
        ok = check_password_hash(u["pw_hash"] if u else _DUMMY_HASH, request.form.get("password", ""))
        if not (u and ok):
            rate_add(f"lf:ip:{ip}")
            rate_add(f"lf:u:{name}")
            flash("Correo o contraseña incorrectos.", "error")
            return render_template("auth.html", tab="login")
        if u["is_banned"]:
            flash("Esta cuenta está suspendida." + (f" Motivo: {u['ban_reason']}" if u["ban_reason"] else ""), "error")
            return render_template("auth.html", tab="login")
        session.clear()
        session["uid"] = u["id"]
        session.permanent = True
        db().execute("UPDATE users SET last_login_at=?, last_ip=? WHERE id=?", (now(), ip, u["id"]))
        return redirect(safe_next(request.args.get("next")) or url_for("u.dashboard"))
    return render_template("auth.html", tab="login")


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("u.index"))


# ----------------------------------------------------------------------------
# Panel
# ----------------------------------------------------------------------------
@bp.get("/dashboard")
@login_required
def dashboard():
    u = current_user()
    d = db()
    stats = d.execute(
        "SELECT COALESCE(SUM(status='approved'),0) ok, COALESCE(SUM(status='pending'),0) pend,"
        " COALESCE(SUM(status='rejected'),0) bad FROM submissions WHERE user_id=?", (u["id"],)).fetchone()
    pending_amt = 0
    for r in d.execute("SELECT t.price, t.split_json FROM submissions s JOIN tasks t ON t.id=s.task_id"
                       " WHERE s.user_id=? AND s.status='pending'", (u["id"],)):
        pending_amt += compute_split(r["price"], json.loads(r["split_json"]), u["referrer_id"] is not None)["worker"]
    unseen = d.execute("SELECT COALESCE(SUM(reward),0) amt, COUNT(*) n FROM submissions WHERE user_id=? AND reward_seen=0",
                       (u["id"],)).fetchone()
    reward_flash = unseen["amt"] if unseen["n"] else 0
    if unseen["n"]:
        d.execute("UPDATE submissions SET reward_seen=1 WHERE user_id=? AND reward_seen=0", (u["id"],))
    recent = d.execute("SELECT * FROM ledger WHERE user_id=? ORDER BY id DESC LIMIT 6", (u["id"],)).fetchall()
    open_tasks = d.execute("SELECT COUNT(*) FROM tasks WHERE status='active' AND owner_id != ?", (u["id"],)).fetchone()[0]
    return render_template("dashboard.html", stats=stats, recent=recent, pending_amt=pending_amt,
                           lvl=level_info(stats["ok"]), reward_flash=reward_flash, open_tasks=open_tasks)


# ----------------------------------------------------------------------------
# Trabajar: lista de tareas, iniciar y enviar captura
# ----------------------------------------------------------------------------
def _cleanup_claims():
    db().execute("DELETE FROM submissions WHERE status='started' AND started_at < ?",
                 (now() - S_int("claim_minutes") * 60,))


AVAILABLE_SQL = ("t.quantity - t.approved_count - (SELECT COUNT(*) FROM submissions s WHERE s.task_id=t.id AND"
                 " (s.status='pending' OR (s.status='started' AND s.started_at > :cutoff)))")


@bp.get("/tasks")
@login_required
def tasks():
    u = current_user()
    _cleanup_claims()
    platform = request.args.get("platform", "")
    params = {"uid": u["id"], "cutoff": now() - S_int("claim_minutes") * 60}
    extra = ""
    if platform in PLATFORMS:
        extra, params["plat"] = " AND t.platform = :plat", platform
    rows = db().execute(f"""
        SELECT * FROM (
          SELECT t.*, pc.label, {AVAILABLE_SQL} AS available FROM tasks t LEFT JOIN price_catalog pc ON pc.platform=t.platform AND pc.action=t.action
          WHERE t.status='active' AND t.owner_id != :uid {extra}
            AND NOT EXISTS (SELECT 1 FROM submissions s WHERE s.task_id=t.id AND s.user_id=:uid)
            AND NOT EXISTS (SELECT 1 FROM action_log al JOIN social_accounts sa
                              ON sa.platform=al.platform AND sa.handle_key=al.handle_key AND sa.user_id=:uid
                            WHERE al.platform=t.platform AND al.action=t.action AND al.target_key=t.target_key)
        ) WHERE available > 0 ORDER BY price DESC, id DESC LIMIT 60""", params).fetchall()
    active = db().execute(
        "SELECT s.*, t.platform, t.action, t.price, t.split_json FROM submissions s JOIN tasks t ON t.id=s.task_id"
        " WHERE s.user_id=? AND s.status='started' AND s.started_at > ? ORDER BY s.started_at",
        (u["id"], params["cutoff"])).fetchall()
    accts = {r["platform"]: r["status"] for r in db().execute("SELECT platform, status FROM social_accounts WHERE user_id=?", (u["id"],))}
    return render_template("tasks.html", rows=rows, active=active, platform=platform, accts=accts,
                           claim_min=S_int("claim_minutes"), cat=catalog(), split_of=_worker_part)


def _worker_part(row):
    """Recompensa del trabajador para una campaña (reparto congelado)."""
    return json.loads(row["split_json"])["worker"]


def _acct(d, uid, platform):
    return d.execute("SELECT * FROM social_accounts WHERE user_id=? AND platform=?", (uid, platform)).fetchone()


def _needs_verified():
    return S("require_verified_accounts") == "1"


def _daily_used(d, uid, platform):
    if platform == "website":
        q, p = "t.platform = 'website'", ()
    else:
        q, p = "t.platform = ?", (platform,)
    return d.execute(
        f"SELECT COUNT(*) FROM submissions s JOIN tasks t ON t.id=s.task_id WHERE s.user_id=? AND s.started_at>=? AND {q}",
        (uid, day_start()) + p).fetchone()[0]


def _daily_limit(platform):
    return S_int("daily_limit_web") if platform == "website" else S_int("daily_limit_social")


@bp.get("/tasks/<int:tid>")
@login_required
def task_view(tid):
    u = current_user()
    _cleanup_claims()
    t = db().execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
    if not t:
        abort(404)
    sub = db().execute("SELECT * FROM submissions WHERE task_id=? AND user_id=?", (tid, u["id"])).fetchone()
    if t["status"] != "active" and not sub:
        abort(404)
    handle = _acct(db(), u["id"], t["platform"])
    label = db().execute("SELECT label FROM price_catalog WHERE platform=? AND action=?", (t["platform"], t["action"])).fetchone()
    problem = None
    if t["platform"] in NEEDS_ACCOUNT and not sub:
        if not handle:
            problem = f"Primero vincula tu cuenta de {PLATFORMS[t['platform']]['name']} en tu perfil."
        elif _needs_verified() and handle["status"] != "verified":
            problem = ("Tu cuenta está pendiente de revisión: el equipo la verificará pronto."
                       if handle["status"] == "pending" else "Tu cuenta fue rechazada. Revisa tu perfil.")
    used = _daily_used(db(), u["id"], t["platform"])
    wait = 0
    if sub and sub["status"] == "started":
        wait = max(0, S_int("min_task_seconds") - (now() - sub["started_at"]))
    left = max(0, sub["started_at"] + S_int("claim_minutes") * 60 - now()) if sub and sub["status"] == "started" else 0
    return render_template("task_view.html", t=t, sub=sub, label=label["label"] if label else t["action"], problem=problem,
                           handle=handle["handle"] if handle else None,
                           used=used, limit=_daily_limit(t["platform"]), wait=wait, left=left,
                           claim_min=S_int("claim_minutes"), own=t["owner_id"] == u["id"])


@bp.post("/tasks/<int:tid>/start")
@login_required
def task_start(tid):
    u = current_user()
    if not rate_ok(f"start:{u['id']}", 80, 3600):
        abort(429, "Vas muy rápido. Espera un poco.")
    _cleanup_claims()
    with tx() as d:
        t = d.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        err = None
        if not t or t["status"] != "active":
            err = "Esta tarea ya no está disponible."
        elif t["owner_id"] == u["id"]:
            err = "No puedes hacer tus propias campañas."
        elif d.execute("SELECT 1 FROM submissions WHERE task_id=? AND user_id=?", (tid, u["id"])).fetchone():
            err = "Ya hiciste esta tarea."
        if not err:
            handle = None
            if t["platform"] in NEEDS_ACCOUNT:
                row = d.execute("SELECT handle, handle_key, status FROM social_accounts WHERE user_id=? AND platform=?",
                                (u["id"], t["platform"])).fetchone()
                if not row:
                    err = f"Primero vincula tu cuenta de {PLATFORMS[t['platform']]['name']} en tu perfil."
                elif _needs_verified() and row["status"] != "verified":
                    err = "Tu cuenta social aún no está verificada por el equipo."
                else:
                    handle = row["handle"]
                    if d.execute("SELECT 1 FROM action_log WHERE platform=? AND action=? AND target_key=? AND handle_key=?",
                                 (t["platform"], t["action"], t["target_key"], row["handle_key"])).fetchone():
                        err = "Tu cuenta ya realizó esta acción antes."
        if not err and _daily_used(d, u["id"], t["platform"]) >= _daily_limit(t["platform"]):
            err = "Llegaste al límite diario para esta plataforma. Vuelve mañana."
        if not err:
            taken = d.execute(
                "SELECT COUNT(*) FROM submissions WHERE task_id=? AND (status='pending' OR status='started')", (tid,)
            ).fetchone()[0]
            if t["quantity"] - t["approved_count"] - taken <= 0:
                err = "Los cupos de esta tarea se acaban de agotar."
        if err:
            flash(err, "error")
            return redirect(url_for("u.tasks"))
        d.execute("INSERT INTO submissions(task_id, user_id, status, handle, started_at) VALUES (?,?,?,?,?)",
                  (tid, u["id"], "started", handle, now()))
    return redirect(url_for("u.task_view", tid=tid))


@bp.post("/tasks/<int:tid>/submit")
@login_required
def task_submit(tid):
    u = current_user()
    if not rate_ok(f"submit:{u['id']}", 60, 3600):
        abort(429, "Vas muy rápido. Espera un poco.")
    f = request.files.get("screenshot")
    saved = None
    try:
        with tx() as d:
            sub = d.execute("SELECT * FROM submissions WHERE task_id=? AND user_id=?", (tid, u["id"])).fetchone()
            t = d.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
            if not sub or sub["status"] != "started":
                flash("No tienes esta tarea en curso.", "error")
                return redirect(url_for("u.tasks"))
            if now() - sub["started_at"] > S_int("claim_minutes") * 60 or t["status"] != "active":
                d.execute("DELETE FROM submissions WHERE id=?", (sub["id"],))
                flash("La tarea expiró o fue cancelada. Puedes volver a empezarla si sigue disponible.", "error")
                return redirect(url_for("u.tasks"))
            if now() - sub["started_at"] < S_int("min_task_seconds"):
                flash("Has enviado demasiado rápido. Completa la tarea de verdad y vuelve a intentarlo.", "error")
                return redirect(url_for("u.task_view", tid=tid))
            data = f.read(5 * 1024 * 1024 + 1) if f else b""
            ext = sniff_image(data)
            if not data or len(data) > 5 * 1024 * 1024 or not ext:
                flash("Sube una captura válida (PNG, JPG o WEBP, máximo 5 MB).", "error")
                return redirect(url_for("u.task_view", tid=tid))
            digest = hashlib.sha256(data).hexdigest()
            if d.execute("SELECT 1 FROM submissions WHERE shot_hash=?", (digest,)).fetchone():
                flash("Esa captura ya fue usada antes. Sube una captura nueva de tu propia acción.", "error")
                return redirect(url_for("u.task_view", tid=tid))
            acct = d.execute("SELECT handle_key FROM social_accounts WHERE user_id=? AND platform=?",
                             (u["id"], t["platform"])).fetchone()
            if t["platform"] == "website" or not acct:
                a_key, h_key = t["target_key"], f"user:{u['id']}"
            else:
                a_key, h_key = t["target_key"], acct["handle_key"]
            try:
                d.execute("INSERT INTO action_log(platform, action, target_key, handle_key, submission_id)"
                          " VALUES (?,?,?,?,?)", (t["platform"], t["action"], a_key, h_key, sub["id"]))
            except sqlite3.IntegrityError:
                d.execute("DELETE FROM submissions WHERE id=?", (sub["id"],))
                flash("Tu cuenta ya realizó esta acción antes.", "error")
                return redirect(url_for("u.tasks"))
            saved = f"{secrets.token_hex(16)}.{ext}"
            with open(os.path.join(current_app.config["UPLOAD_DIR"], saved), "wb") as out:
                out.write(data)
            d.execute("UPDATE submissions SET status='pending', submitted_at=?, shot_file=?, shot_hash=?, submit_ip=?"
                      " WHERE id=?", (now(), saved, digest, client_ip(), sub["id"]))
    except Exception:
        if saved:
            try:
                os.remove(os.path.join(current_app.config["UPLOAD_DIR"], saved))
            except OSError:
                pass
        raise
    flash("¡Captura enviada! La revisaremos pronto y el pago llegará a tu saldo.", "ok")
    return redirect(url_for("u.my_tasks"))


@bp.get("/my/tasks")
@login_required
def my_tasks():
    rows = db().execute(
        "SELECT s.*, t.platform, t.action, t.url, t.price, t.split_json, pc.label FROM submissions s JOIN tasks t ON t.id=s.task_id"
        " LEFT JOIN price_catalog pc ON pc.platform=t.platform AND pc.action=t.action"
        " WHERE s.user_id=? AND s.status != 'started' ORDER BY s.id DESC LIMIT 100", (current_user()["id"],)).fetchall()
    return render_template("my_tasks.html", rows=rows, split_of=_worker_part)


@bp.get("/shot/<int:sid>")
@login_required
def shot(sid):
    u = current_user()
    s = db().execute("SELECT user_id, shot_file FROM submissions WHERE id=?", (sid,)).fetchone()
    if not s or not s["shot_file"] or not (u["is_admin"] or s["user_id"] == u["id"]):
        abort(404)
    resp = send_from_directory(current_app.config["UPLOAD_DIR"], s["shot_file"])
    resp.headers["Cache-Control"] = "private, max-age=3600"
    return resp


# ----------------------------------------------------------------------------
# Perfil: redes sociales (revisión manual), wallet, contraseña
# ----------------------------------------------------------------------------
@bp.get("/profile")
@login_required
def profile():
    u = current_user()
    accounts = {r["platform"]: r for r in db().execute("SELECT * FROM social_accounts WHERE user_id=?", (u["id"],))}
    pending_w = db().execute("SELECT 1 FROM withdrawals WHERE user_id=? AND status='pending'", (u["id"],)).fetchone()
    return render_template("profile.html", accounts=accounts, social=NEEDS_ACCOUNT, pending_w=bool(pending_w))


def _save_upload(data, ext):
    name = f"{secrets.token_hex(16)}.{ext}"
    with open(os.path.join(current_app.config["UPLOAD_DIR"], name), "wb") as out:
        out.write(data)
    return name


@bp.post("/profile/social")
@login_required
def link_social():
    """La cuenta queda PENDIENTE hasta que un administrador la revise (antigüedad, foto y 3+ publicaciones)."""
    u = current_user()
    platform = request.form.get("platform", "")
    handle, key = clean_handle(request.form.get("handle"))
    if platform not in NEEDS_ACCOUNT:
        abort(400)
    f = request.files.get("proof")
    data = f.read(5 * 1024 * 1024 + 1) if f else b""
    ext = sniff_image(data) if data else None
    if not handle:
        flash("Escribe tu nombre de usuario sin espacios (por ejemplo: mi_cuenta).", "error")
    elif not ext or len(data) > 5 * 1024 * 1024:
        flash("Sube una captura de tu perfil (PNG, JPG o WEBP, máx. 5 MB) donde se vea la foto, la antigüedad y tus publicaciones.", "error")
    elif not rate_ok(f"link:{u['id']}", 10, 86400):
        flash("Demasiados intentos hoy.", "error")
    else:
        try:
            with tx() as d:
                old = d.execute("SELECT * FROM social_accounts WHERE user_id=? AND platform=?", (u["id"], platform)).fetchone()
                proof = _save_upload(data, ext)
                if old and old["status"] != "rejected":
                    flash("Ya tienes una cuenta en esa red. Si necesitas cambiarla, contacta con soporte.", "error")
                    os.remove(os.path.join(current_app.config["UPLOAD_DIR"], proof))
                    return redirect(url_for("u.profile"))
                if old:
                    d.execute("UPDATE social_accounts SET handle=?, handle_key=?, status='pending', proof_file=?, review_note=NULL,"
                              " created_at=? WHERE id=?", (handle, key, proof, now(), old["id"]))
                else:
                    d.execute("INSERT INTO social_accounts(user_id, platform, handle, handle_key, status, proof_file, created_at)"
                              " VALUES (?,?,?,?, 'pending', ?, ?)", (u["id"], platform, handle, key, proof, now()))
            notify_admin(f"🔎 Cuenta social por verificar\n{u['username']}: {PLATFORMS[platform]['name']} @{handle}\n"
                         f"Panel: {request.host_url}admin/accounts")
            flash(f"Cuenta de {PLATFORMS[platform]['name']} enviada a revisión: @{handle}. Te avisaremos al verificarla.", "ok")
        except sqlite3.IntegrityError:
            flash("Ese usuario social ya pertenece a otra persona.", "error")
    return redirect(url_for("u.profile"))


@bp.get("/proof/<int:aid>")
@login_required
def proof(aid):
    u = current_user()
    r = db().execute("SELECT user_id, proof_file FROM social_accounts WHERE id=?", (aid,)).fetchone()
    if not r or not r["proof_file"] or not (u["is_admin"] or r["user_id"] == u["id"]):
        abort(404)
    resp = send_from_directory(current_app.config["UPLOAD_DIR"], r["proof_file"])
    resp.headers["Cache-Control"] = "private, max-age=3600"
    return resp


def _valid_wallet(net, addr):
    if net == "sol":
        return valid_solana(addr)
    return bool(re.fullmatch(r"0x[0-9a-fA-F]{40}", addr or ""))


@bp.post("/profile/wallet")
@login_required
def set_wallet():
    u = current_user()
    addr = request.form.get("wallet", "").strip()
    net = request.form.get("network", "sol")
    if net not in DEPOSIT_NETWORKS:
        abort(400)
    if not rate_ok(f"wallet:{u['id']}", 5, 3600):
        flash("Demasiados intentos. Espera un poco.", "error")
    elif not check_password_hash(u["pw_hash"], request.form.get("password", "")):
        flash("La contraseña actual no es correcta.", "error")
    elif not _valid_wallet(net, addr):
        flash("Esa no parece una dirección válida para la red elegida.", "error")
    elif db().execute("SELECT 1 FROM withdrawals WHERE user_id=? AND status='pending'", (u["id"],)).fetchone():
        flash("Tienes un retiro en proceso. Espera a que se pague para cambiar la wallet.", "error")
    elif addr == u["wallet"]:
        flash("Esa ya es tu wallet.", "info")
    else:
        try:
            with tx() as d:
                d.execute("UPDATE users SET wallet=?, wallet_net=?, wallet_changed_at=? WHERE id=?", (addr, net, now(), u["id"]))
            flash("Wallet guardada. Solo se permite una wallet por cuenta y no puede repetirse en otra.", "ok")
        except sqlite3.IntegrityError:
            flash("Esa wallet ya está vinculada a otra cuenta.", "error")
    return redirect(url_for("u.profile"))


@bp.post("/profile/name")
@login_required
def set_name():
    name = request.form.get("name", "").strip()[:60]
    if len(name) < 2:
        flash("Escribe un nombre de al menos 2 caracteres.", "error")
    else:
        db().execute("UPDATE users SET display_name=? WHERE id=?", (name, current_user()["id"]))
        flash("Perfil actualizado.", "ok")
    return redirect(url_for("u.profile"))


@bp.post("/profile/password")
@login_required
def change_password():
    u = current_user()
    new = request.form.get("new", "")
    if not check_password_hash(u["pw_hash"], request.form.get("current", "")):
        flash("La contraseña actual no es correcta.", "error")
    elif len(new) < 8 or new != request.form.get("new2", new):
        flash("La nueva contraseña debe tener 8+ caracteres y coincidir en ambos campos.", "error")
    else:
        db().execute("UPDATE users SET pw_hash=? WHERE id=?", (generate_password_hash(new), u["id"]))
        flash("Contraseña actualizada.", "ok")
    return redirect(url_for("u.profile"))


# ----------------------------------------------------------------------------
# Anunciar: campañas (precio SIEMPRE del catálogo, calculado en el servidor)
# ----------------------------------------------------------------------------
@bp.get("/ads")
@login_required
def ads():
    rows = db().execute(
        "SELECT t.*, pc.label, (SELECT COUNT(*) FROM submissions s WHERE s.task_id=t.id AND s.status='pending') pending"
        " FROM tasks t LEFT JOIN price_catalog pc ON pc.platform=t.platform AND pc.action=t.action"
        " WHERE owner_id=? ORDER BY id DESC LIMIT 100", (current_user()["id"],)).fetchall()
    cat, dist = catalog(), active_distribution()
    price_json = json.dumps({p: [{"action": r["action"], "label": r["label"], "price": r["price"]} for r in rs]
                             for p, rs in cat.items() if rs}).replace("<", "\\u003c")
    dist_json = json.dumps([{"key": i["key"], "label": i["label"], "bp": i["bp"]} for i in dist])
    domains = {p: (v["domains"] or []) for p, v in PLATFORMS.items()}
    return render_template("ads.html", rows=rows, cat=cat, dist=dist, price_json=price_json, dist_json=dist_json,
                           domains_json=json.dumps(domains))


@bp.post("/ads/new")
@login_required
def ad_new():
    u = current_user()
    form = request.form
    platform, action = form.get("platform", ""), form.get("action", "")
    errors = []
    row = catalog_row(platform, action) if platform in PLATFORMS else None
    if not row:
        abort(400)  # incluye acciones prohibidas (comentario negativo, reportes) y manipulaciones
    dist = active_distribution()
    if not dist:
        flash("El reparto está en configuración. Vuelve a intentarlo en un momento.", "error")
        return redirect(url_for("u.ads"))
    url, key = normalize_url(form.get("url"), platform, action)
    if not url:
        errors.append(key)
    try:
        qty = int(form.get("quantity", ""))
    except ValueError:
        qty = 0
    if not 5 <= qty <= 10000:
        errors.append("La cantidad debe estar entre 5 y 10.000.")
    instr = form.get("instructions", "").strip()[:300]
    if not errors:
        price = row["price"]  # el navegador NO decide el precio
        total = qty * price
        status = "active" if (u["is_admin"] or S("tasks_need_approval") != "1") else "review"
        bp = {i["key"]: i["bp"] for i in dist}
        try:
            with tx() as d:
                cur = d.execute(
                    "INSERT INTO tasks(owner_id, platform, action, url, target_key, instructions, quantity, price,"
                    " split_json, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (u["id"], platform, action, url, key, instr, qty, price, json.dumps(bp), status, now()))
                add_ledger(u["id"], "ads", "task_reserve", -total, "task", cur.lastrowid,
                           f"Reserva de campaña #{cur.lastrowid}")
            flash("Campaña creada." + (" Un administrador la revisará antes de publicarla." if status == "review"
                                       else " Ya está visible para los trabajadores."), "ok")
            return redirect(url_for("u.ads"))
        except sqlite3.IntegrityError:
            errors.append(f"Saldo publicitario insuficiente. Necesitas {usd(total)}.")
    for e in errors:
        flash(e, "error")
    return redirect(url_for("u.ads"))


@bp.get("/ads/<int:tid>")
@login_required
def ad_view(tid):
    u = current_user()
    t = db().execute("SELECT t.*, pc.label FROM tasks t LEFT JOIN price_catalog pc ON pc.platform=t.platform AND pc.action=t.action"
                     " WHERE t.id=? AND t.owner_id=?", (tid, u["id"])).fetchone()
    if not t:
        abort(404)
    subs = db().execute(
        "SELECT s.id, s.status, s.handle, s.submitted_at FROM submissions s WHERE task_id=? AND status != 'started'"
        " ORDER BY s.id DESC LIMIT 200", (tid,)).fetchall()
    return render_template("ad_view.html", t=t, subs=subs, parts=json.loads(t["split_json"]))


@bp.post("/ads/<int:tid>/<op>")
@login_required
def ad_action(tid, op):
    u = current_user()
    if op == "cancel":
        ok, msg = services.cancel_task(tid, owner_id=u["id"])
        flash(msg, "ok" if ok else "error")
    elif op in ("pause", "resume"):
        want, new = ("active", "paused") if op == "pause" else ("paused", "active")
        cur = db().execute("UPDATE tasks SET status=? WHERE id=? AND owner_id=? AND status=?",
                           (new, tid, u["id"], want))
        flash("Campaña actualizada." if cur.rowcount else "No se pudo cambiar el estado.", "ok" if cur.rowcount else "error")
    else:
        abort(404)
    return redirect(url_for("u.ads"))


# ----------------------------------------------------------------------------
# Dinero: cartera, depósitos, retiros, referidos
# ----------------------------------------------------------------------------
@bp.get("/wallet")
@login_required
def wallet():
    u = current_user()
    rows = db().execute("SELECT * FROM ledger WHERE user_id=? ORDER BY id DESC LIMIT 60", (u["id"],)).fetchall()
    deps = db().execute("SELECT * FROM deposits WHERE user_id=? ORDER BY id DESC LIMIT 10", (u["id"],)).fetchall()
    wds = db().execute("SELECT * FROM withdrawals WHERE user_id=? ORDER BY id DESC LIMIT 10", (u["id"],)).fetchall()
    pend = db().execute("SELECT 1 FROM withdrawals WHERE user_id=? AND status='pending'", (u["id"],)).fetchone()
    return render_template("wallet.html", rows=rows, deps=deps, wds=wds, nets=DEPOSIT_NETWORKS, wallets={
        k: S(v[1]) for k, v in DEPOSIT_NETWORKS.items()}, min_deposit=S_usd("min_deposit"), minw=S_usd("min_withdraw"),
        fee_bp=S_int("withdraw_fee_bp"), has_pending=bool(pend))


@bp.post("/wallet/transfer")
@login_required
def transfer():
    u = current_user()
    amount = parse_usd(request.form.get("amount"))
    if not amount:
        flash("Escribe un monto válido.", "error")
        return redirect(url_for("u.wallet"))
    try:
        with tx():
            add_ledger(u["id"], "earn", "transfer_out", -amount, note="Pasado a saldo publicitario")
            add_ledger(u["id"], "ads", "transfer_in", amount, note="Desde tus ganancias")
        flash(f"Pasaste {usd(amount)} de ganancias a saldo publicitario.", "ok")
    except sqlite3.IntegrityError:
        flash("No tienes tantas ganancias disponibles.", "error")
    return redirect(url_for("u.wallet"))


_TXID = {"sol": r"[1-9A-HJ-NP-Za-km-z]{60,100}", "bsc": r"0x[0-9a-fA-F]{64}"}


@bp.post("/deposit")
@login_required
def deposit():
    u = current_user()
    net = request.form.get("network", "sol")
    amount = parse_usd(request.form.get("amount"))
    txid = request.form.get("txid", "").strip()
    if net not in DEPOSIT_NETWORKS:
        abort(400)
    if not amount or amount < S_usd("min_deposit"):
        flash(f"El depósito mínimo es {usd(S_usd('min_deposit'))}.", "error")
    elif not re.fullmatch(_TXID[net], txid):
        flash("Pega el ID de transacción (hash) tal como aparece en tu wallet o en el explorador.", "error")
    elif db().execute("SELECT COUNT(*) FROM deposits WHERE user_id=? AND status='pending'", (u["id"],)).fetchone()[0] >= 3:
        flash("Ya tienes 3 depósitos pendientes. Espera a que se revisen.", "error")
    else:
        try:
            with tx() as d:
                d.execute("INSERT INTO deposits(user_id, amount, network, txid, status, created_at) VALUES (?,?,?,?,?,?)",
                          (u["id"], amount, net, txid, "pending", now()))
            notify_admin(f"💰 Depósito por verificar\nUsuario: {u['username']} ({u['code']})\n"
                         f"Monto declarado: {usd(amount)} · {DEPOSIT_NETWORKS[net][0]}\nTx: {txid}\nPanel: {request.host_url}admin/deposits")
            flash("Depósito enviado (comisión de Pirata Coin: 0%). Lo acreditaremos cuando verifiquemos la transacción.", "ok")
        except sqlite3.IntegrityError:
            flash("Ese ID de transacción ya fue registrado.", "error")
    return redirect(url_for("u.wallet"))


@bp.post("/withdraw")
@login_required
def withdraw():
    u = current_user()
    minw = S_usd("min_withdraw")
    fee_bp = S_int("withdraw_fee_bp")
    amount = parse_usd(request.form.get("amount"))
    if not captcha_ok(request.form):
        flash("El CAPTCHA no es correcto. Inténtalo con el código nuevo.", "error")
        return redirect(url_for("u.wallet") + "#retirar")
    if not rate_ok(f"wd:{u['id']}", 6, 3600):
        abort(429, "Demasiados intentos de retiro. Espera un poco.")
    try:
        if not u["wallet"]:
            flash("Primero guarda tu wallet en tu perfil.", "error")
        elif not amount or amount < minw:
            flash(f"El retiro mínimo es {usd(minw)}.", "error")
        else:
            fee, net = withdraw_fee(amount, fee_bp)  # siempre calculado en el servidor, sobre el importe bruto
            with tx() as d:
                if d.execute("SELECT 1 FROM withdrawals WHERE user_id=? AND status='pending'", (u["id"],)).fetchone():
                    flash("Ya tienes un retiro en proceso.", "error")
                    return redirect(url_for("u.wallet"))
                fresh = d.execute("SELECT wallet, wallet_net FROM users WHERE id=?", (u["id"],)).fetchone()
                add_ledger(u["id"], "earn", "withdraw_hold", -amount, note="Solicitud de retiro")
                cur = d.execute("INSERT INTO withdrawals(user_id, amount, fee_bp, fee, net, network, wallet, status, created_at, due_at)"
                                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                                (u["id"], amount, fee_bp, fee, net, fresh["wallet_net"] or "sol", fresh["wallet"], "pending",
                                 now(), now() + 24 * 3600))
            r = user_risk(u["id"])
            alerts = "; ".join(m for _, m in r["flags"]) or "ninguna"
            notify_admin(f"💸 Solicitud de retiro #{cur.lastrowid}\nUsuario: {u['username']} (ID {u['code']})\n"
                         f"Bruto: {usd(amount)} · comisión: {usd(fee)} · NETO a pagar: {usd(net)}\n"
                         f"Red: {DEPOSIT_NETWORKS.get(fresh['wallet_net'] or 'sol')[0]}\nWallet: {fresh['wallet']}\n"
                         f"Tareas aprobadas: {r['approved']} | rechazadas: {r['rejected']}\nAlertas: {alerts}\n"
                         f"Panel: {request.host_url}admin/withdrawals")
            flash(f"Solicitud enviada: solicitas {usd(amount)}, comisión {usd(fee)}, recibirás {usd(net)}. Pagamos en menos de 24 horas.", "ok")
    except sqlite3.IntegrityError:
        flash("No tienes saldo suficiente.", "error")
    return redirect(url_for("u.wallet"))


@bp.get("/api/sol-price")
def sol_price():
    """Precio de SOL en USD para la calculadora (informativo). Si no hay red, responde sin precio."""
    p = sol_price_usd()
    return {"usd": p}


@bp.get("/referrals")
@login_required
def referrals():
    u = current_user()
    d = db()
    people = d.execute(
        "SELECT x.username, x.created_at, (SELECT COUNT(*) FROM submissions s WHERE s.user_id=x.id AND s.status='approved') done"
        " FROM users x WHERE x.referrer_id=? ORDER BY x.id DESC LIMIT 100", (u["id"],)).fetchall()
    hist = d.execute("SELECT * FROM ledger WHERE user_id=? AND kind='referral' ORDER BY id DESC LIMIT 50", (u["id"],)).fetchall()
    earned = d.execute("SELECT COALESCE(SUM(amount),0) FROM ledger WHERE user_id=? AND kind='referral'",
                       (u["id"],)).fetchone()[0]
    link = f"{request.host_url}register?ref={u['code']}"
    return render_template("referrals.html", people=people, hist=hist, earned=earned, link=link)

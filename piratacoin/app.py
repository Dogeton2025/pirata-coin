"""Pirata Coin - plataforma comunitaria de tareas y recompensas.

Uso:
    python app.py create-admin USUARIO CORREO (crea el administrador)
    python app.py run                         (arranca en http://127.0.0.1:5000)
    python app.py seed-demo                   (datos de PRUEBA, solo para local)
"""
import getpass
import json
import os
import secrets
import sys

from flask import Flask, render_template, request, g, url_for
from werkzeug.security import generate_password_hash

import core

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Iconos de marca (Simple Icons, CC0): el trazo SVG de cada red.
NET_PATHS = {
  "tiktok": "M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z",
  "youtube": "M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z",
  "telegram": "M11.944 0A12 12 0 0 0 0 12a12 12 0 0 0 12 12 12 12 0 0 0 12-12A12 12 0 0 0 12 0a12 12 0 0 0-.056 0zm4.962 7.224c.1-.002.321.023.465.14a.506.506 0 0 1 .171.325c.016.093.036.306.02.472-.18 1.898-.962 6.502-1.36 8.627-.168.9-.499 1.201-.82 1.23-.696.065-1.225-.46-1.9-.902-1.056-.693-1.653-1.124-2.678-1.8-1.185-.78-.417-1.21.258-1.91.177-.184 3.247-2.977 3.307-3.23.007-.032.014-.15-.056-.212s-.174-.041-.249-.024c-.106.024-1.793 1.14-5.061 3.345-.48.33-.913.49-1.302.48-.428-.008-1.252-.241-1.865-.44-.752-.245-1.349-.374-1.297-.789.027-.216.325-.437.893-.663 3.498-1.524 5.83-2.529 6.998-3.014 3.332-1.386 4.025-1.627 4.476-1.635z",
  "instagram": "M7.0301.084c-1.2768.0602-2.1487.264-2.911.5634-.7888.3075-1.4575.72-2.1228 1.3877-.6652.6677-1.075 1.3368-1.3802 2.127-.2954.7638-.4956 1.6365-.552 2.914-.0564 1.2775-.0689 1.6882-.0626 4.947.0062 3.2586.0206 3.6671.0825 4.9473.061 1.2765.264 2.1482.5635 2.9107.308.7889.72 1.4573 1.388 2.1228.6679.6655 1.3365 1.0743 2.1285 1.38.7632.295 1.6361.4961 2.9134.552 1.2773.056 1.6884.069 4.9462.0627 3.2578-.0062 3.668-.0207 4.9478-.0814 1.28-.0607 2.147-.2652 2.9098-.5633.7889-.3086 1.4578-.72 2.1228-1.3881.665-.6682 1.0745-1.3378 1.3795-2.1284.2957-.7632.4966-1.636.552-2.9124.056-1.2809.0692-1.6898.063-4.948-.0063-3.2583-.021-3.6668-.0817-4.9465-.0607-1.2797-.264-2.1487-.5633-2.9117-.3084-.7889-.72-1.4568-1.3876-2.1228C21.2982 1.33 20.628.9208 19.8378.6165 19.074.321 18.2017.1197 16.9244.0645 15.6471.0093 15.236-.005 11.977.0014 8.718.0076 8.31.0215 7.0301.0839m.1402 21.6932c-1.17-.0509-1.8053-.2453-2.2287-.408-.5606-.216-.96-.4771-1.3819-.895-.422-.4178-.6811-.8186-.9-1.378-.1644-.4234-.3624-1.058-.4171-2.228-.0595-1.2645-.072-1.6442-.079-4.848-.007-3.2037.0053-3.583.0607-4.848.05-1.169.2456-1.805.408-2.2282.216-.5613.4762-.96.895-1.3816.4188-.4217.8184-.6814 1.3783-.9003.423-.1651 1.0575-.3614 2.227-.4171 1.2655-.06 1.6447-.072 4.848-.079 3.2033-.007 3.5835.005 4.8495.0608 1.169.0508 1.8053.2445 2.228.408.5608.216.96.4754 1.3816.895.4217.4194.6816.8176.9005 1.3787.1653.4217.3617 1.056.4169 2.2263.0602 1.2655.0739 1.645.0796 4.848.0058 3.203-.0055 3.5834-.061 4.848-.051 1.17-.245 1.8055-.408 2.2294-.216.5604-.4763.96-.8954 1.3814-.419.4215-.8181.6811-1.3783.9-.4224.1649-1.0577.3617-2.2262.4174-1.2656.0595-1.6448.072-4.8493.079-3.2045.007-3.5825-.006-4.848-.0608M16.953 5.5864A1.44 1.44 0 1 0 18.39 4.144a1.44 1.44 0 0 0-1.437 1.4424M5.8385 12.012c.0067 3.4032 2.7706 6.1557 6.173 6.1493 3.4026-.0065 6.157-2.7701 6.1506-6.1733-.0065-3.4032-2.771-6.1565-6.174-6.1498-3.403.0067-6.156 2.771-6.1496 6.1738M8 12.0077a4 4 0 1 1 4.008 3.9921A3.9996 3.9996 0 0 1 8 12.0077",
  "facebook": "M9.101 23.691v-7.98H6.627v-3.667h2.474v-1.58c0-4.085 1.848-5.978 5.858-5.978.401 0 .955.042 1.468.103a8.68 8.68 0 0 1 1.141.195v3.325a8.623 8.623 0 0 0-.653-.036 26.805 26.805 0 0 0-.733-.009c-.707 0-1.259.096-1.675.309a1.686 1.686 0 0 0-.679.622c-.258.42-.374.995-.374 1.752v1.297h3.919l-.386 2.103-.287 1.564h-3.246v8.245C19.396 23.238 24 18.179 24 12.044c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.628 3.874 10.35 9.101 11.647Z",
  "x": "M14.234 10.162 22.977 0h-2.072l-7.591 8.824L7.251 0H.258l9.168 13.343L.258 24H2.33l8.016-9.318L16.749 24h6.993zm-2.837 3.299-.929-1.329L3.076 1.56h3.182l5.965 8.532.929 1.329 7.754 11.09h-3.182z",
  "whatsapp": "M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z",
  "website": "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20Zm7.93 6h-3.24a15.7 15.7 0 0 0-1.24-3.6A8.03 8.03 0 0 1 19.93 8ZM12 4.07A13.9 13.9 0 0 1 14.13 8h-4.26A13.9 13.9 0 0 1 12 4.07ZM4.07 16h3.24c.3 1.27.72 2.48 1.24 3.6A8.03 8.03 0 0 1 4.07 16ZM4.07 8h3.24A15.7 15.7 0 0 0 6.5 12c0 1.38.28 2.72.81 4H4.07a8.03 8.03 0 0 1 0-8Zm8 11.93A13.9 13.9 0 0 1 9.87 16h4.26A13.9 13.9 0 0 1 12 19.93ZM13.6 14a14.5 14.5 0 0 1-3.2 0 12.9 12.9 0 0 1-.87-4c.17-1.37.46-2.7.87-4h3.2c.41 1.3.7 2.63.87 4a12.9 12.9 0 0 1-.87 4Zm.85 5.6c.52-1.12.94-2.33 1.24-3.6h3.24a8.03 8.03 0 0 1-4.48 3.6ZM16.69 14c.53-1.28.81-2.62.81-4s-.28-2.72-.81-4h3.24a8.03 8.03 0 0 1 0 8h-3.24ZM9.55 4.4A15.7 15.7 0 0 0 8.31 8H4.07a8.03 8.03 0 0 1 5.48-3.6Z",
}
NET_COLORS = {"tiktok": "#F4F7FF", "youtube": "#FF4E45", "telegram": "#26A5E4", "instagram": "#FF0069",
              "facebook": "#4d94ff", "x": "#F4F7FF", "whatsapp": "#25D366", "website": "#00E5FF"}


def action_label(platform_action):
    """'tiktok:like' -> 'Like'. Lee el nombre del catálogo (editable por el admin)."""
    try:
        p, a = platform_action.split(":", 1)
    except ValueError:
        return platform_action
    row = core.db().execute("SELECT label FROM price_catalog WHERE platform=? AND action=?", (p, a)).fetchone()
    return row["label"] if row else a


def create_app():
    app = Flask(__name__, instance_path=os.path.join(BASE_DIR, "instance"))
    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(os.path.join(app.instance_path, "uploads"), exist_ok=True)

    key_file = os.path.join(app.instance_path, "secret_key")
    if not os.path.exists(key_file):
        with open(key_file, "w") as f:
            f.write(secrets.token_hex(32))
        try:
            os.chmod(key_file, 0o600)
        except OSError:
            pass
    with open(key_file) as f:
        file_key = f.read().strip()
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or file_key,
        DATABASE=os.environ.get("DATABASE") or os.path.join(app.instance_path, "piratacoin.db"),
        UPLOAD_DIR=os.path.join(app.instance_path, "uploads"),
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
        SESSION_COOKIE_NAME="pc_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",  # ponlo en 1 cuando uses HTTPS
        PERMANENT_SESSION_LIFETIME=14 * 24 * 3600,
    )
    if os.environ.get("TRUST_PROXY") == "1":  # detrás de nginx/Cloudflare
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    core.init_db(app)
    app.teardown_appcontext(core.close_db)

    from views_user import bp as user_bp
    from views_admin import bp as admin_bp
    from game import bp as game_bp
    app.register_blueprint(game_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")

    # --- plantillas -------------------------------------------------------
    app.jinja_env.filters["usd"] = core.usd
    app.jinja_env.filters["dt"] = core.fmt_dt
    app.jinja_env.filters["plat"] = lambda p: core.PLATFORMS.get(p, {}).get("name", p)
    app.jinja_env.filters["act"] = action_label
    app.jinja_env.filters["pct"] = lambda bp: f"{bp / 100:g}%"
    app.jinja_env.filters["fromjson"] = json.loads
    app.jinja_env.globals["netpath"] = NET_PATHS
    app.jinja_env.globals["netcolor"] = NET_COLORS
    app.jinja_env.globals["captcha_new"] = core.captcha_issue
    app.jinja_env.globals["turnstile_key"] = os.environ.get("TURNSTILE_SITE_KEY", "") if core.turnstile_enabled() else ""
    app.jinja_env.globals["csrf_token"] = core.csrf_token
    app.jinja_env.globals["m"] = app.jinja_env.get_template("_m.html").module  # macros disponibles en todas las plantillas

    @app.context_processor
    def inject():
        return {
            "me": core.current_user(),
            "csrf_token": core.csrf_token,
            "site_name": core.S("site_name"),
            "PLATFORMS": core.PLATFORMS,
            "worker_reward": core.worker_reward,
            "tg": core.S("community_channel_url"),
            "static_img": lambda f: url_for("static", filename="img/" + f),
            "photo_url": lambda f: (url_for("u.crew_photo", name=f) if f and f.startswith("crew_") else url_for("static", filename="img/" + (f or "logo-coin.webp"))),
        }

    # --- seguridad en cada petición --------------------------------------
    @app.before_request
    def protect():
        if request.method == "POST":
            core.check_csrf()

    @app.after_request
    def headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
            "script-src 'self' https://challenges.cloudflare.com; frame-src https://challenges.cloudflare.com; "
            "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'self'"
        )
        if request.endpoint and not request.endpoint.startswith("static"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    for code, msg in {400: "Petición no válida", 403: "Acceso denegado", 404: "No encontrado",
                      413: "El archivo es demasiado grande (máximo 5 MB)", 429: "Demasiados intentos"}.items():
        app.register_error_handler(code, lambda e, code=code, msg=msg: (
            render_template("error.html", code=code, title=msg, detail=getattr(e, "description", "")), code))

    @app.errorhandler(500)
    def server_error(e):
        return render_template("error.html", code=500, title="Error del servidor",
                               detail="Algo falló de nuestro lado. Inténtalo otra vez en un momento."), 500

    return app


def _create_user(username, password, admin=False, ref=None, ip="cli", email=None):
    d = core.db()
    em, key = core.normalize_email(email or f"{username.lower()}@pirata.local")
    d.execute(
        "INSERT INTO users(code, username, display_name, email, email_key, pw_hash, is_admin, referrer_id, signup_ip,"
        " last_ip, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (core.new_user_code(), username, username, em, key, generate_password_hash(password), int(admin), ref, ip, ip,
         core.now()),
    )
    return d.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()


def cli(argv):
    app = create_app()
    cmd = argv[1] if len(argv) > 1 else "run"

    if cmd == "run":
        host = os.environ.get("HOST", "127.0.0.1")
        port = int(os.environ.get("PORT", "5000"))
        print(f"\n  Pirata Coin en  http://{host}:{port}\n")
        app.run(host=host, port=port, debug=os.environ.get("DEBUG") == "1")

    elif cmd == "create-admin":
        name = argv[2] if len(argv) > 2 else input("Usuario admin: ").strip()
        email = argv[3] if len(argv) > 3 else input("Correo del admin: ").strip()
        if not core.normalize_email(email)[0]:
            sys.exit("Correo no válido.")
        if not core.valid_username(name):
            sys.exit("Usuario no válido (3-20 letras, números o _).")
        pw = getpass.getpass("Contraseña (mínimo 10 caracteres): ")
        if len(pw) < 10 or pw != getpass.getpass("Repite la contraseña: "):
            sys.exit("Las contraseñas no coinciden o son demasiado cortas.")
        with app.app_context():
            u = core.db().execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()
            if u:
                core.db().execute("UPDATE users SET is_admin=1, pw_hash=? WHERE id=?",
                                  (generate_password_hash(pw), u["id"]))
                print("Usuario existente convertido en admin y contraseña actualizada.")
            else:
                _create_user(name, pw, admin=True, email=email)
                print(f"Admin '{name}' creado. Entra en /login y luego abre /admin")

    elif cmd == "seed-demo":
        # SOLO PARA PRUEBAS LOCALES: usuarios con contraseña conocida.
        with app.app_context():
            d = core.db()
            if d.execute("SELECT 1 FROM users WHERE username='demo_admin'").fetchone():
                sys.exit("Los datos demo ya existen.")
            pw = "demo12345678"
            admin = _create_user("demo_admin", pw, admin=True, email="admin@demo.test")
            adv = _create_user("demo_anunciante", pw, email="anunciante@demo.test")
            _create_user("demo_ana", pw, ref=adv["id"], email="ana@demo.test")
            _create_user("demo_luis", pw, email="luis@demo.test")
            bp = {i["key"]: i["bp"] for i in core.active_distribution()}
            with core.tx():
                core.add_ledger(adv["id"], "ads", "admin_adjust", 20 * core.MICRO, note="Saldo demo")
                d.execute("UPDATE settings SET value='0' WHERE key='max_accounts_per_ip'")
                d.execute("UPDATE settings SET value='5' WHERE key='min_task_seconds'")
                for plat, act, url, qty in [("tiktok", "follow", "https://www.tiktok.com/@cuenta_demo", 20),
                                            ("instagram", "like", "https://www.instagram.com/p/DEMO123/", 50),
                                            ("youtube", "short", "https://www.youtube.com/shorts/demoVid123", 100),
                                            ("website", "visit", "https://ejemplo.com/oferta", 100)]:
                    clean, key = core.normalize_url(url, plat, act)
                    price = core.catalog_row(plat, act)["price"]
                    core.add_ledger(adv["id"], "ads", "task_reserve", -price * qty, note="Campaña demo")
                    d.execute(
                        "INSERT INTO tasks(owner_id, platform, action, url, target_key, quantity, price, split_json,"
                        " status, created_at) VALUES (?,?,?,?,?,?,?,?, 'active', ?)",
                        (adv["id"], plat, act, clean, key, qty, price, json.dumps(bp), core.now()),
                    )
            print("Datos demo creados. Todos usan la contraseña: demo12345678")
            print("  demo_admin (admin) | demo_anunciante | demo_ana | demo_luis")
            print("  ¡NO uses estos usuarios en un servidor real!")

    else:
        print(__doc__)


if __name__ == "__main__":
    cli(sys.argv)

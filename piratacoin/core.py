"""Núcleo: base de datos, ajustes, dinero, seguridad y utilidades."""
import hashlib
import hmac
import ipaddress
import os
import re
import secrets
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import abort, current_app, flash, g, redirect, request, session, url_for

MICRO = 1_000_000  # 1 USD = 1_000_000 unidades internas (todo el dinero son enteros)

# ----------------------------------------------------------------------------
# Catálogo de plataformas y acciones (precios oficiales del PDF v1.0)
# ----------------------------------------------------------------------------
PLATFORMS = {
    "tiktok": {"name": "TikTok", "domains": ["tiktok.com"]},
    "youtube": {"name": "YouTube", "domains": ["youtube.com", "youtu.be"]},
    "telegram": {"name": "Telegram", "domains": ["t.me", "telegram.me", "telegram.org"]},
    "instagram": {"name": "Instagram", "domains": ["instagram.com"]},
    "facebook": {"name": "Facebook", "domains": ["facebook.com", "fb.com", "fb.watch"]},
    "x": {"name": "X", "domains": ["x.com", "twitter.com"]},
    "whatsapp": {"name": "WhatsApp", "domains": ["whatsapp.com", "wa.me"]},
    "website": {"name": "Tráfico web", "domains": None},
}
SOCIAL = [p for p in PLATFORMS if p != "website"]
# Cuentas que hay que vincular (WhatsApp canales y web no requieren cuenta propia verificada)
NEEDS_ACCOUNT = ["tiktok", "youtube", "telegram", "instagram", "facebook", "x"]

# Acciones prohibidas: nunca se aceptan, ni siquiera con una petición manipulada.
BLOCKED_ACTIONS = {"negative_comment", "report_account", "report", "negative"}

# (plataforma, acción, nombre visible, precio en micro-USD)
CATALOG_SEED = [
    ("tiktok", "like", "Like", 5_000), ("tiktok", "follow", "Seguidores", 50_000),
    ("tiktok", "comment", "Comentario positivo", 50_000), ("tiktok", "share", "Compartir publicación", 10_000),
    ("tiktok", "reel", "Ver Reel", 7_000),
    ("youtube", "like", "Like", 5_000), ("youtube", "follow", "Suscriptores", 20_000),
    ("youtube", "comment", "Comentario positivo", 20_000), ("youtube", "share", "Compartir en otras redes", 10_000),
    ("youtube", "short", "Ver video corto / Reel", 5_000), ("youtube", "long", "Ver video largo", 10_000),
    ("telegram", "like", "Like o reacción", 5_000), ("telegram", "follow", "Seguidores (grupos y canales)", 10_000),
    ("telegram", "comment", "Comentario positivo", 10_000), ("telegram", "share", "Compartir en grupos", 5_000),
    ("instagram", "like", "Like", 5_000), ("instagram", "follow", "Seguidores", 20_000),
    ("instagram", "comment", "Comentario positivo", 20_000), ("instagram", "share", "Compartir publicación", 10_000),
    ("instagram", "reel", "Ver Reel", 7_000),
    ("facebook", "like", "Like o reacciones", 3_000), ("facebook", "follow", "Seguidores en páginas", 10_000),
    ("facebook", "comment", "Comentario positivo", 10_000), ("facebook", "share", "Compartir publicación", 10_000),
    ("facebook", "reel", "Ver Reel", 7_000),
    ("x", "like", "Like", 3_000), ("x", "follow", "Seguidores", 10_000),
    ("x", "comment", "Comentario positivo", 10_000), ("x", "share", "Compartir publicación", 10_000),
    ("whatsapp", "follow", "Seguidores en canales", 10_000),
    ("website", "visit", "Visita a página de terceros durante 40 segundos", 10_000),
]

# Reparto del tesoro (puntos básicos: 10000 = 100 %)
DIST_SEED = [
    ("worker", "Trabajador", "El pirata que completó la tarea y cuya evidencia fue aprobada.", 6000, "#F5B82E"),
    ("company", "Empresa", "Operación y desarrollo de la plataforma Pirata Coin.", 2000, "#895CFF"),
    ("referral", "Invitación", "Para quien invitó al trabajador. Si no tiene referente, este 5% va a la empresa.", 500, "#00E5FF"),
    ("admins", "Administradores", "Revisión de evidencias y gestión de la plataforma.", 500, "#FF3CAC"),
    ("security", "Seguridad", "Protección antifraude y seguridad de las cuentas.", 500, "#B7FF3C"),
    ("game", "Fondo del Mar", "Premios del juego Ciber-Pirata: cae en cofres de oro para los miembros registrados.", 500, "#37FF9D"),
]
POOLS = {"company": "Empresa", "admins": "Administradores", "security": "Seguridad",
         "game": "Fondo del Mar (juego)", "network": "Comisiones de retiro (red)"}
GAME_CHEST_MICROS = 1_000            # cada cofre real vale $0.001
GAME_RAIN_CHESTS = 10                # cofres reales por lluvia
GAME_RAIN_MICROS = GAME_CHEST_MICROS * GAME_RAIN_CHESTS   # $0.010: al llegar el fondo a esto, llueve
GAME_RAIN_SECONDS = 240              # tiempo que duran los cofres en el mar antes de volver al fondo
GAME_HOT_SECONDS = 45                # botín caliente: no se puede cobrar hasta pasados 45 s del último cofre

SOCIAL_LINKS_SEED = [
    ("youtube", "YouTube", "Tutoriales, novedades y la bitácora audiovisual de la flota.", ""),
    ("telegram", "Telegram", "El canal oficial de la flota: avisos rápidos, misiones destacadas y novedades de la comunidad.",
     "https://t.me/Pirata_Coin_Canal"),
    ("tiktok", "TikTok", "Clips cortos con novedades, retos y recompensas destacadas.", ""),
    ("instagram", "Instagram", "La vida a bordo: imágenes, historias y anuncios de la tripulación.", ""),
    ("facebook", "Facebook", "Comunidad, publicaciones y soporte para nuevos piratas.", ""),
    ("x", "X", "Anuncios breves y actualizaciones en tiempo real.", ""),
]
# (clave, nombre, color, marco)
CREW_RANKS_SEED = [
    ("capitan", "Capitán", "#F5B82E", "marco-1.webp"),
    ("contramaestre", "Contramaestre", "#3D9BFF", "marco-2.webp"),
    ("comodoro", "Comodoro", "#9D4DFF", "marco-3.webp"),
    ("almirante", "Almirante", "#FF2E4D", "marco-4.webp"),
]
# Miembros entregados por el propietario (PDF v1.0, sección 13). Nada inventado.
CREW_SEED = [
    ("capitan", "Michel Díaz", "Líder del Proyecto", "El Capitán marca el rumbo de Pirata Coin: la visión del proyecto, las reglas del reparto y la palabra final en cada travesía.", "miembro-capitan.jpg"),
    ("contramaestre", "Elieser Tirado", "Operaciones", "Coordina las rutas diarias: que cada misión llegue a su puerto.", "miembro-contramaestre.jpg"),
    ("comodoro", "Nelson Rodríguez", "Desarrollo y seguridad informática", "Mantiene el barco a flote: código, servidores y que cada misión funcione sin tormentas. Vigila la seguridad informática de la web: que el tesoro llegue a cada pirata y a salvo.", "miembro-comodoro.jpg"),
    ("almirante", "Reinier Jomarrón", "Comunidad", "La voz de la tripulación: comunidad, referidos y que ningún pirata navegue solo.", "miembro-almirante.jpg"),
]

LEVELS = [(0, "Grumete"), (5, "Marinero"), (25, "Contramaestre"), (100, "Capitán"), (500, "Almirante")]

DEFAULT_SETTINGS = {
    "site_name": "Pirata Coin",
    "withdraw_fee_bp": "1000",    # 10 % de comisión de retiro, calculada sobre el importe bruto
    "min_withdraw": "2.00",       # USD
    "min_deposit": "1.00",        # USD (los depósitos no tienen comisión propia)
    "daily_limit_social": "5",    # tareas por día y por red social
    "daily_limit_web": "20",      # visitas web por día
    "max_accounts_per_ip": "3",   # 0 = sin límite (útil solo para pruebas locales)
    "min_task_seconds": "15",     # tiempo mínimo entre abrir la tarea y enviar la captura
    "claim_minutes": "30",        # tiempo máximo para completar una tarea iniciada
    "tasks_need_approval": "1",   # las campañas nuevas pasan por revisión del admin
    "require_verified_accounts": "1",  # solo cuentas sociales verificadas por el admin pueden hacer tareas
    "banner_price_day": "3.00",   # USD por 24 h de banner en la portada
    "deposit_wallet_sol": "2tczM4pxSTvz5AnHaAwnnGZQKSNZEpT94aXNjyt9243Q",
    "deposit_wallet_bsc": "0x102f3dD0df624Da575e5F89f5B55277806b27AeA",
    "community_group_url": "https://t.me/PC_Comunidad_es",
    "community_channel_url": "https://t.me/Pirata_Coin_Canal",
    "tz_offset": "-5",            # Cuba (UTC-5)
    "registration_open": "1",
    "game_enabled": "1",          # el juego Ciber-Pirata (solo miembros registrados)
    "game_min_tasks": "0",        # tareas aprobadas necesarias para poder cobrar cofres (0 = ninguna)
    "hero_image": "portada-2.webp",
}
DEPOSIT_NETWORKS = {"sol": ("Solana (USDT)", "deposit_wallet_sol"), "bsc": ("BNB Smart Chain (USDT BEP20)", "deposit_wallet_bsc")}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  display_name TEXT,
  email TEXT,
  email_key TEXT UNIQUE,
  pw_hash TEXT NOT NULL,
  is_admin INTEGER NOT NULL DEFAULT 0,
  is_banned INTEGER NOT NULL DEFAULT 0,
  ban_reason TEXT,
  referrer_id INTEGER REFERENCES users(id),
  balance_earn INTEGER NOT NULL DEFAULT 0 CHECK (balance_earn >= 0),
  balance_ads INTEGER NOT NULL DEFAULT 0 CHECK (balance_ads >= 0),
  wallet TEXT,
  wallet_net TEXT,
  wallet_changed_at INTEGER,
  signup_ip TEXT,
  last_ip TEXT,
  created_at INTEGER NOT NULL,
  last_login_at INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_users_wallet ON users(wallet) WHERE wallet IS NOT NULL;

CREATE TABLE IF NOT EXISTS social_accounts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  platform TEXT NOT NULL,
  handle TEXT NOT NULL,
  handle_key TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',   -- pending | verified | rejected
  proof_file TEXT,
  review_note TEXT,
  reviewed_at INTEGER,
  created_at INTEGER NOT NULL,
  UNIQUE (user_id, platform),
  UNIQUE (platform, handle_key)
);

CREATE TABLE IF NOT EXISTS price_catalog (
  platform TEXT NOT NULL,
  action TEXT NOT NULL,
  label TEXT NOT NULL,
  price INTEGER NOT NULL CHECK (price > 0),
  active INTEGER NOT NULL DEFAULT 1,
  sort INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (platform, action)
);
CREATE TABLE IF NOT EXISTS price_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  platform TEXT NOT NULL, action TEXT NOT NULL,
  old_price INTEGER, new_price INTEGER, old_active INTEGER, new_active INTEGER,
  admin_id INTEGER, created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS distribution_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  active INTEGER NOT NULL DEFAULT 0,
  note TEXT, admin_id INTEGER, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS distribution_items (
  version_id INTEGER NOT NULL REFERENCES distribution_versions(id),
  key TEXT NOT NULL, label TEXT NOT NULL, description TEXT, bp INTEGER NOT NULL CHECK (bp >= 0),
  color TEXT NOT NULL, sort INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (version_id, key)
);

CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_id INTEGER NOT NULL REFERENCES users(id),
  platform TEXT NOT NULL,
  action TEXT NOT NULL,
  url TEXT NOT NULL,
  target_key TEXT NOT NULL,
  instructions TEXT,
  quantity INTEGER NOT NULL CHECK (quantity >= 0),
  price INTEGER NOT NULL CHECK (price > 0),
  split_json TEXT NOT NULL,          -- reparto congelado al crear la campaña
  status TEXT NOT NULL,
  approved_count INTEGER NOT NULL DEFAULT 0,
  reject_reason TEXT,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_tasks_status ON tasks(status, platform);

CREATE TABLE IF NOT EXISTS submissions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id INTEGER NOT NULL REFERENCES tasks(id),
  user_id INTEGER NOT NULL REFERENCES users(id),
  status TEXT NOT NULL,
  handle TEXT,
  started_at INTEGER NOT NULL,
  submitted_at INTEGER,
  reviewed_at INTEGER,
  reviewed_by INTEGER REFERENCES users(id),
  shot_file TEXT,
  shot_hash TEXT,
  reward INTEGER,
  parts_json TEXT,
  reward_seen INTEGER NOT NULL DEFAULT 1,
  reject_reason TEXT,
  submit_ip TEXT,
  UNIQUE (task_id, user_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_sub_hash ON submissions(shot_hash) WHERE shot_hash IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_sub_status ON submissions(status, submitted_at);
CREATE INDEX IF NOT EXISTS ix_sub_user ON submissions(user_id, status);

-- Registro de acciones ya hechas: la misma cuenta social no puede repetir
-- la misma acción sobre el mismo objetivo, aunque salga y vuelva a entrar.
CREATE TABLE IF NOT EXISTS action_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  platform TEXT NOT NULL,
  action TEXT NOT NULL,
  target_key TEXT NOT NULL,
  handle_key TEXT NOT NULL,
  submission_id INTEGER NOT NULL,
  UNIQUE (platform, action, target_key, handle_key)
);

CREATE TABLE IF NOT EXISTS ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  bucket TEXT NOT NULL CHECK (bucket IN ('earn','ads')),
  kind TEXT NOT NULL,
  amount INTEGER NOT NULL,
  ref_type TEXT,
  ref_id INTEGER,
  note TEXT,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ledger_user ON ledger(user_id, id);

-- Cuentas internas de la empresa (empresa, administradores, seguridad, comisiones de retiro).
CREATE TABLE IF NOT EXISTS pool_ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pool TEXT NOT NULL,
  amount INTEGER NOT NULL,
  kind TEXT NOT NULL,
  ref_type TEXT, ref_id INTEGER, base INTEGER, bp INTEGER, note TEXT,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_pool ON pool_ledger(pool, id);

CREATE TABLE IF NOT EXISTS game_rains (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  decoys TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS game_chests (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rain_id INTEGER NOT NULL REFERENCES game_rains(id),
  x INTEGER NOT NULL, y INTEGER NOT NULL,
  micros INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','held','paid','lost','expired')),
  user_id INTEGER REFERENCES users(id),
  claimed_at INTEGER,
  settled_at INTEGER
);
CREATE INDEX IF NOT EXISTS ix_gchest_status ON game_chests(status, rain_id);
CREATE INDEX IF NOT EXISTS ix_gchest_user ON game_chests(user_id, status);

CREATE TABLE IF NOT EXISTS deposits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  amount INTEGER NOT NULL CHECK (amount > 0),
  network TEXT NOT NULL DEFAULT 'sol',
  txid TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL,
  reject_reason TEXT,
  created_at INTEGER NOT NULL,
  reviewed_at INTEGER
);

CREATE TABLE IF NOT EXISTS withdrawals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  amount INTEGER NOT NULL CHECK (amount > 0),   -- importe bruto solicitado
  fee_bp INTEGER NOT NULL DEFAULT 1000,
  fee INTEGER NOT NULL DEFAULT 0,
  net INTEGER NOT NULL DEFAULT 0,
  network TEXT NOT NULL DEFAULT 'sol',
  wallet TEXT NOT NULL,
  status TEXT NOT NULL,
  txid TEXT,
  reject_reason TEXT,
  created_at INTEGER NOT NULL,
  due_at INTEGER NOT NULL,
  reviewed_at INTEGER
);

CREATE TABLE IF NOT EXISTS social_links (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key TEXT NOT NULL, name TEXT NOT NULL, description TEXT, url TEXT,
  active INTEGER NOT NULL DEFAULT 1, sort INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS crew_ranks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key TEXT NOT NULL UNIQUE, name TEXT NOT NULL, color TEXT NOT NULL, frame_file TEXT, sort INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS crew_members (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rank_id INTEGER NOT NULL REFERENCES crew_ranks(id),
  name TEXT NOT NULL, role TEXT, bio TEXT, photo_file TEXT,
  active INTEGER NOT NULL DEFAULT 1, sort INTEGER NOT NULL DEFAULT 0, joined_at INTEGER
);

CREATE TABLE IF NOT EXISTS support_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER, email TEXT NOT NULL, topic TEXT, message TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open', created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS captchas (
  id TEXT PRIMARY KEY, code TEXT NOT NULL, expires_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rate_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key TEXT NOT NULL,
  ts INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_rate ON rate_events(key, ts);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  admin_id INTEGER,
  action TEXT NOT NULL,
  target TEXT,
  detail TEXT,
  created_at INTEGER NOT NULL
);
"""


# ----------------------------------------------------------------------------
# Base de datos
# ----------------------------------------------------------------------------
def db():
    if "db" not in g:
        conn = sqlite3.connect(current_app.config["DATABASE"], timeout=15, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 15000")
        g.db = conn
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.executescript(SCHEMA)
    for k, v in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, v))
    t = int(time.time())
    # Los datos iniciales se siembran SOLO si la tabla está vacía (nunca pisan lo que edite el admin).
    if not conn.execute("SELECT 1 FROM price_catalog").fetchone():
        conn.executemany("INSERT INTO price_catalog(platform, action, label, price, active, sort) VALUES (?,?,?,?,1,?)",
                         [(p, a, lbl, pr, i) for i, (p, a, lbl, pr) in enumerate(CATALOG_SEED)])
    if not conn.execute("SELECT 1 FROM distribution_versions").fetchone():
        cur = conn.execute("INSERT INTO distribution_versions(active, note, created_at) VALUES (1, 'Reparto inicial (PDF v1.0)', ?)", (t,))
        conn.executemany("INSERT INTO distribution_items(version_id, key, label, description, bp, color, sort) VALUES (?,?,?,?,?,?,?)",
                         [(cur.lastrowid, k, lbl, d, bp, c, i) for i, (k, lbl, d, bp, c) in enumerate(DIST_SEED)])
    # Migración: añade el 5 % del Fondo del Mar (juego) tomándolo de la parte del trabajador (65 → 60).
    # Solo si el reparto activo aún no tiene la parte "game"; los repartos viejos y las campañas ya creadas no cambian.
    av = conn.execute("SELECT id FROM distribution_versions WHERE active=1 ORDER BY id DESC LIMIT 1").fetchone()
    if av and not conn.execute("SELECT 1 FROM distribution_items WHERE version_id=? AND key='game'", (av[0],)).fetchone():
        items = conn.execute("SELECT key,label,description,bp,color,sort FROM distribution_items WHERE version_id=? ORDER BY sort",
                             (av[0],)).fetchall()
        comp = next((i[3] for i in items if i[0] == "worker"), 0)
        if comp >= 500:
            conn.execute("UPDATE distribution_versions SET active=0")
            cur = conn.execute("INSERT INTO distribution_versions(active, note, created_at) VALUES (1, ?, ?)",
                               ("Reparto 60/20/5/5/5/5: se añade el Fondo del Mar (juego) 5 %, tomado del trabajador", t))
            gd = DIST_SEED[-1]
            rows = [(cur.lastrowid, k, lbl, d, (b - 500 if k == "worker" else b), c, so) for k, lbl, d, b, c, so in items]
            rows.append((cur.lastrowid, gd[0], gd[1], gd[2], 500, gd[4], len(rows)))
            conn.executemany("INSERT INTO distribution_items(version_id, key, label, description, bp, color, sort) VALUES (?,?,?,?,?,?,?)", rows)
    if not conn.execute("SELECT 1 FROM social_links").fetchone():
        conn.executemany("INSERT INTO social_links(key, name, description, url, active, sort) VALUES (?,?,?,?,1,?)",
                         [(k, n, d, u, i) for i, (k, n, d, u) in enumerate(SOCIAL_LINKS_SEED)])
    if not conn.execute("SELECT 1 FROM crew_ranks").fetchone():
        conn.executemany("INSERT INTO crew_ranks(key, name, color, frame_file, sort) VALUES (?,?,?,?,?)",
                         [(k, n, c, f, i) for i, (k, n, c, f) in enumerate(CREW_RANKS_SEED)])
        for i, (rk, name, role, bio, photo) in enumerate(CREW_SEED):
            rid = conn.execute("SELECT id FROM crew_ranks WHERE key=?", (rk,)).fetchone()[0]
            conn.execute("INSERT INTO crew_members(rank_id, name, role, bio, photo_file, active, sort, joined_at)"
                         " VALUES (?,?,?,?,?,1,?,?)", (rid, name, role, bio, photo, i, t))
    conn.commit()
    conn.close()


@contextmanager
def tx():
    """Transacción con bloqueo de escritura: todo el dinero pasa por aquí."""
    conn = db()
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def now():
    return int(time.time())


# ----------------------------------------------------------------------------
# Ajustes
# ----------------------------------------------------------------------------
def settings():
    if "settings" not in g:
        rows = db().execute("SELECT key, value FROM settings").fetchall()
        s = dict(DEFAULT_SETTINGS)
        s.update({r["key"]: r["value"] for r in rows})
        g.settings = s
    return g.settings


def S(key):
    return settings()[key]


def S_int(key):
    try:
        return int(settings()[key])
    except (ValueError, KeyError):
        return int(DEFAULT_SETTINGS[key])


def S_usd(key):
    return parse_usd(settings()[key]) or 0


# ----------------------------------------------------------------------------
# Dinero
# ----------------------------------------------------------------------------
def parse_usd(text):
    """'0.05' -> 50000. Devuelve None si no es válido (máx. 6 decimales, > 0)."""
    text = str(text or "").strip()
    if not re.fullmatch(r"\d{1,7}([.,]\d{1,6})?", text):  # solo dígitos y un separador decimal
        return None
    try:
        d = Decimal(text.replace(",", "."))
    except InvalidOperation:
        return None
    if not d.is_finite() or d <= 0 or d > Decimal("1000000"):
        return None
    scaled = d * MICRO
    if scaled != scaled.to_integral_value():
        return None
    return int(scaled)


def usd(micro):
    if micro is None:
        return "-"
    neg = micro < 0
    d = Decimal(abs(micro)) / MICRO
    s = f"{d:.6f}".rstrip("0")
    whole, _, frac = s.partition(".")
    frac = frac.ljust(2, "0")
    return f"{'-' if neg else ''}${whole}.{frac}"


def add_ledger(user_id, bucket, kind, amount, ref_type=None, ref_id=None, note=None):
    """Mueve dinero y deja constancia. Debe llamarse dentro de tx()."""
    col = "balance_earn" if bucket == "earn" else "balance_ads"
    db().execute(f"UPDATE users SET {col} = {col} + ? WHERE id = ?", (amount, user_id))
    db().execute(
        "INSERT INTO ledger(user_id, bucket, kind, amount, ref_type, ref_id, note, created_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (user_id, bucket, kind, amount, ref_type, ref_id, note, now()),
    )


def catalog(active_only=True):
    """Catálogo de precios: {plataforma: [filas]} ordenado como en el PDF."""
    q = "SELECT * FROM price_catalog" + (" WHERE active=1" if active_only else "") + " ORDER BY sort"
    out = {p: [] for p in PLATFORMS}
    for r in db().execute(q):
        if r["platform"] in out and r["action"] not in BLOCKED_ACTIONS:
            out[r["platform"]].append(r)
    return out


def catalog_row(platform, action):
    if action in BLOCKED_ACTIONS:
        return None
    return db().execute("SELECT * FROM price_catalog WHERE platform=? AND action=? AND active=1",
                        (platform, action)).fetchone()


def active_distribution():
    """Reparto vigente: lista de filas, o [] si no hay una configuración válida."""
    v = db().execute("SELECT id FROM distribution_versions WHERE active=1 ORDER BY id DESC LIMIT 1").fetchone()
    if not v:
        return []
    items = db().execute("SELECT * FROM distribution_items WHERE version_id=? ORDER BY sort", (v["id"],)).fetchall()
    return items if valid_distribution({i["key"]: i["bp"] for i in items}) else []


REQUIRED_PARTS = ("worker", "company", "referral", "admins", "security")
ALL_PARTS = REQUIRED_PARTS + ("game",)   # "game" es opcional: los repartos antiguos no lo tienen (= 0)


def valid_distribution(bp):
    return all(k in bp for k in REQUIRED_PARTS) and sum(bp.values()) == 10_000 and all(v >= 0 for v in bp.values())


def compute_split(price, bp, has_referrer):
    """Reparte un pago (micro-USD) según puntos básicos. La suma es EXACTAMENTE el precio.

    Trabajador y fondos se redondean hacia abajo; el resto (centésimas de micro) lo absorbe la empresa.
    Sin referente, la parte de invitación se asigna a la empresa (regla del PDF v1.0)."""
    parts = {k: price * bp.get(k, 0) // 10_000 for k in ALL_PARTS}
    if not has_referrer:
        parts["company"] += parts["referral"]
        parts["referral"] = 0
    parts["company"] += price - sum(parts.values())
    assert sum(parts.values()) == price
    return parts


def add_pool(pool, amount, kind, ref_type=None, ref_id=None, base=None, bp=None, note=None):
    if amount:
        db().execute(
            "INSERT INTO pool_ledger(pool, amount, kind, ref_type, ref_id, base, bp, note, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?)", (pool, amount, kind, ref_type, ref_id, base, bp, note, now()))


def worker_reward(task):
    import json
    return json.loads(task["split_json"])["worker"]


def withdraw_fee(gross, fee_bp):
    fee = gross * fee_bp // 10_000
    return fee, gross - fee


def level_info(approved):
    name, nxt = LEVELS[0][1], None
    for i, (need, lbl) in enumerate(LEVELS):
        if approved >= need:
            name = lbl
            nxt = LEVELS[i + 1] if i + 1 < len(LEVELS) else None
    return {"name": name, "next": nxt[1] if nxt else None, "need": nxt[0] if nxt else None,
            "pct": 100 if not nxt else min(100, int(approved * 100 / nxt[0]))}


def audit(action, target="", detail=""):
    uid = session.get("uid")
    db().execute(
        "INSERT INTO audit(admin_id, action, target, detail, created_at) VALUES (?,?,?,?,?)",
        (uid, action, str(target), str(detail)[:500], now()),
    )


# ----------------------------------------------------------------------------
# Validaciones
# ----------------------------------------------------------------------------
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def valid_solana(addr):
    if not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", addr or ""):
        return False
    n = 0
    for c in addr:
        n = n * 58 + _B58.index(c)
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    raw = b"\x00" * (len(addr) - len(addr.lstrip("1"))) + raw
    return len(raw) == 32


def valid_username(u):
    return bool(re.fullmatch(r"[A-Za-z0-9_]{3,20}", u or ""))


def clean_handle(raw):
    h = (raw or "").strip().lstrip("@").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{2,40}", h):
        return None, None
    return h, h.lower()


SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "cutt.ly", "ow.ly", "rebrand.ly", "vm.tiktok.com",
              "shorturl.at", "rb.gy", "tiny.cc", "s.id", "lnk.to", "linktr.ee"}
SOCIAL_HOSTS = {d for p in SOCIAL for d in PLATFORMS[p]["domains"]} | {"wa.me"}


def normalize_url(raw, platform, action=None):
    """Devuelve (url_limpia, clave_objetivo) o (None, mensaje_de_error).

    Valida SIEMPRE en el servidor que el enlace pertenece a la red de la tarea."""
    raw = (raw or "").strip()
    if len(raw) > 500:
        return None, "El enlace es demasiado largo."
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw
    try:
        p = urllib.parse.urlsplit(raw)
        host = (p.hostname or "").lower()
    except ValueError:
        return None, "El enlace no es válido."
    if p.scheme not in ("http", "https") or not host or p.username or p.password:
        return None, "El enlace no es válido."
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("m.") and platform != "website":
        host = host[2:]
    if "." not in host or host == "localhost":
        return None, "El enlace no es válido."
    try:
        ipaddress.ip_address(host)
        return None, "No se permiten direcciones IP; usa un dominio."
    except ValueError:
        pass
    if host in SHORTENERS:
        return None, "No se aceptan enlaces acortados; pega el enlace completo."
    domains = PLATFORMS[platform]["domains"]
    if domains and not any(host == d or host.endswith("." + d) for d in domains):
        return None, f"El enlace debe ser de {PLATFORMS[platform]['name']}: un enlace de otra red no es válido aquí."
    if platform == "website" and any(host == d or host.endswith("." + d) for d in SOCIAL_HOSTS):
        return None, "Para tráfico web usa una página web, no un enlace de red social."
    path = p.path.rstrip("/")
    key = f"{host}{path}".lower()
    if platform == "youtube":  # el mismo video con distinto formato de enlace = mismo objetivo
        q = urllib.parse.parse_qs(p.query)
        vid = (q.get("v") or [""])[0] if host.endswith("youtube.com") and path == "/watch" else ""
        if host == "youtu.be":
            vid = path.lstrip("/")
        elif path.startswith(("/shorts/", "/live/")):
            vid = path.split("/")[2] if len(path.split("/")) > 2 else ""
        if vid and re.fullmatch(r"[A-Za-z0-9_-]{6,20}", vid):
            key = f"youtube:{vid}"
            raw_url = f"https://www.youtube.com/watch?v={vid}"
            return raw_url, key
    clean = urllib.parse.urlunsplit((p.scheme, host, p.path, p.query if platform == "website" else "", ""))
    return clean, key


def normalize_email(raw):
    """Clave única de correo: minúsculas, sin +alias y (Gmail) sin puntos. None si no es válido."""
    e = (raw or "").strip().lower()
    if len(e) > 120 or not re.fullmatch(r"[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}", e):
        return None, None
    local, domain = e.rsplit("@", 1)
    local = local.split("+", 1)[0]
    if domain in ("gmail.com", "googlemail.com"):
        local = local.replace(".", "")
        domain = "gmail.com"
    if not local:
        return None, None
    return e, f"{local}@{domain}"


# ----------------------------------------------------------------------------
# CAPTCHA propio (verificado en el servidor, de un solo uso) + Cloudflare Turnstile opcional
# ----------------------------------------------------------------------------
CAPTCHA_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def turnstile_enabled():
    return bool(os.environ.get("TURNSTILE_SITE_KEY") and os.environ.get("TURNSTILE_SECRET"))


def captcha_issue():
    """Crea un captcha nuevo y devuelve su id. El código vive SOLO en la base de datos del servidor."""
    cid = secrets.token_urlsafe(16)
    code = "".join(secrets.choice(CAPTCHA_ALPHABET) for _ in range(5))
    db().execute("DELETE FROM captchas WHERE expires_at < ?", (now(),))
    db().execute("INSERT INTO captchas(id, code, expires_at) VALUES (?,?,?)", (cid, code, now() + 600))
    return cid


def captcha_svg(cid):
    row = db().execute("SELECT code FROM captchas WHERE id=? AND expires_at>?", (cid, now())).fetchone()
    if not row:
        return None
    code = row["code"]
    rnd = secrets.SystemRandom()
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="190" height="64" viewBox="0 0 190 64">',
             '<rect width="190" height="64" rx="10" fill="#0B1026"/>']
    for _ in range(7):
        parts.append(f'<path d="M{rnd.randint(0,190)} {rnd.randint(0,64)} Q{rnd.randint(0,190)} {rnd.randint(0,64)} '
                     f'{rnd.randint(0,190)} {rnd.randint(0,64)}" stroke="{rnd.choice(["#00E5FF","#895CFF","#FF3CAC","#F5B82E"])}" '
                     f'stroke-width="1.6" fill="none" opacity=".7"/>')
    for i, ch in enumerate(code):
        x = 20 + i * 31 + rnd.randint(-3, 3)
        y = 42 + rnd.randint(-5, 5)
        parts.append(f'<text x="{x}" y="{y}" font-size="{rnd.randint(28,34)}" font-family="Verdana,sans-serif" font-weight="700" '
                     f'fill="{rnd.choice(["#F4F7FF","#00E5FF","#F5B82E","#B7FF3C"])}" '
                     f'transform="rotate({rnd.randint(-22,22)} {x} {y})">{ch}</text>')
    for _ in range(30):
        parts.append(f'<circle cx="{rnd.randint(0,190)}" cy="{rnd.randint(0,64)}" r="1.1" fill="#93A2C8"/>')
    parts.append("</svg>")
    return "".join(parts)


def captcha_ok(form):
    """Verifica el captcha enviado. De un solo uso: se borra aunque falle (hay que pedir otro)."""
    if turnstile_enabled():
        token = form.get("cf-turnstile-response", "")
        if not token:
            return False
        try:
            data = urllib.parse.urlencode({"secret": os.environ["TURNSTILE_SECRET"], "response": token,
                                           "remoteip": client_ip()}).encode()
            import json as _j
            res = _j.loads(urllib.request.urlopen(urllib.request.Request(
                "https://challenges.cloudflare.com/turnstile/v0/siteverify", data=data), timeout=8).read())
            return bool(res.get("success"))
        except Exception:
            return False
    cid, ans = form.get("captcha_id", ""), (form.get("captcha_answer", "") or "").strip()
    row = db().execute("SELECT * FROM captchas WHERE id=?", (cid,)).fetchone() if cid else None
    if cid:
        db().execute("DELETE FROM captchas WHERE id=?", (cid,))
    if not row or row["expires_at"] < now() or not ans:
        return False
    return hmac.compare_digest(row["code"], ans.upper())


def sniff_image(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def safe_next(target):
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return None


# ----------------------------------------------------------------------------
# Límites de frecuencia (guardados en la base de datos: valen con varios procesos)
# ----------------------------------------------------------------------------
def rate_count(key, window):
    return db().execute(
        "SELECT COUNT(*) FROM rate_events WHERE key = ? AND ts > ?", (key, now() - window)
    ).fetchone()[0]


def rate_add(key):
    db().execute("INSERT INTO rate_events(key, ts) VALUES (?, ?)", (key, now()))
    if secrets.randbelow(50) == 0:  # limpieza ocasional
        db().execute("DELETE FROM rate_events WHERE ts < ?", (now() - 86400,))


def rate_ok(key, limit, window):
    """True si aún no se superó el límite (y registra el intento)."""
    if rate_count(key, window) >= limit:
        return False
    rate_add(key)
    return True


def client_ip():
    return request.remote_addr or "0.0.0.0"


# ----------------------------------------------------------------------------
# Sesión, CSRF y permisos
# ----------------------------------------------------------------------------
def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def check_csrf():
    sent = request.form.get("_csrf", "")
    real = session.get("_csrf", "")
    if not real or not hmac.compare_digest(sent, real):
        abort(400, "Sesión caducada. Recarga la página e inténtalo de nuevo.")


def current_user():
    if "user" not in g:
        g.user = None
        uid = session.get("uid")
        if uid:
            u = db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            if u and not u["is_banned"]:
                g.user = u
            else:
                session.clear()
    return g.user


def login_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if current_user() is None:
            flash("Inicia sesión para continuar.", "info")
            return redirect(url_for("u.login", next=request.full_path.rstrip("?")))
        return view(*a, **kw)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        u = current_user()
        if u is None:
            return redirect(url_for("u.login", next=request.full_path.rstrip("?")))
        if not u["is_admin"]:
            abort(404)  # no revelamos que el panel existe
        return view(*a, **kw)
    return wrapped


def new_user_code():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(8))
        if not db().execute("SELECT 1 FROM users WHERE code = ?", (code,)).fetchone():
            return code


# ----------------------------------------------------------------------------
# Fechas
# ----------------------------------------------------------------------------
def tz():
    return timezone(timedelta(hours=S_int("tz_offset")))


def fmt_dt(ts):
    if not ts:
        return "-"
    return datetime.fromtimestamp(ts, tz()).strftime("%d/%m/%Y %H:%M")


def day_start():
    local = datetime.now(tz()).replace(hour=0, minute=0, second=0, microsecond=0)
    return int(local.timestamp())


# ----------------------------------------------------------------------------
# Avisos al administrador (Telegram)
# ----------------------------------------------------------------------------
def notify_admin(text):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat = os.environ.get("TELEGRAM_CHAT_ID", "")
    current_app.logger.info("AVISO ADMIN: %s", text.replace("\n", " | "))
    if not token or not chat:
        return

    def _send():
        try:
            data = urllib.parse.urlencode({"chat_id": chat, "text": text, "disable_web_page_preview": "true"}).encode()
            urllib.request.urlopen(
                urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data), timeout=8
            ).read()
        except Exception as exc:  # nunca debe romper la petición del usuario
            print("Telegram no disponible:", exc)

    threading.Thread(target=_send, daemon=True).start()


# ----------------------------------------------------------------------------
# Riesgo de un usuario (lo ve el admin al revisar retiros)
# ----------------------------------------------------------------------------
def user_risk(user_id):
    d = db()
    u = d.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    st = d.execute(
        "SELECT SUM(status='approved') a, SUM(status='rejected') r, SUM(status='pending') p"
        " FROM submissions WHERE user_id = ?", (user_id,)
    ).fetchone()
    approved, rejected = st["a"] or 0, st["r"] or 0
    ref_income = d.execute(
        "SELECT COALESCE(SUM(amount),0) FROM ledger WHERE user_id=? AND kind='referral'", (user_id,)
    ).fetchone()[0]
    task_income = d.execute(
        "SELECT COALESCE(SUM(amount),0) FROM ledger WHERE user_id=? AND kind='task_reward'", (user_id,)
    ).fetchone()[0]
    sums = {r["bucket"]: r["s"] for r in d.execute(
        "SELECT bucket, COALESCE(SUM(amount),0) s FROM ledger WHERE user_id=? GROUP BY bucket", (user_id,))}
    ledger_ok = sums.get("earn", 0) == u["balance_earn"] and sums.get("ads", 0) == u["balance_ads"]
    same_ip = d.execute(
        "SELECT COUNT(*) FROM users WHERE id != ? AND (signup_ip = ? OR last_ip = ? OR signup_ip = ? OR last_ip = ?)",
        (user_id, u["signup_ip"], u["last_ip"], u["last_ip"], u["signup_ip"]),
    ).fetchone()[0]
    flags = []
    if not ledger_ok:
        flags.append(("bad", "El saldo NO coincide con el historial de movimientos."))
    if rejected and rejected >= max(2, (approved + rejected) * 0.3):
        flags.append(("warn", f"Muchas tareas rechazadas ({rejected} de {approved + rejected})."))
    if same_ip:
        flags.append(("warn", f"Comparte IP con otras {same_ip} cuenta(s)."))
    if u["wallet_changed_at"] and now() - u["wallet_changed_at"] < 72 * 3600:
        flags.append(("warn", "Cambió la wallet hace menos de 72 horas."))
    if now() - u["created_at"] < 24 * 3600:
        flags.append(("warn", "Cuenta con menos de 24 horas."))
    if approved < 3:
        flags.append(("info", f"Pocas tareas aprobadas ({approved})."))
    if ref_income > 0 and ref_income > task_income:
        flags.append(("info", "Más de la mitad de sus ingresos vienen de referidos."))
    return {
        "approved": approved, "rejected": rejected, "pending": st["p"] or 0,
        "ref_income": ref_income, "task_income": task_income,
        "ledger_ok": ledger_ok, "same_ip": same_ip, "flags": flags,
    }


# ----------------------------------------------------------------------------
# Precio de SOL (solo informativo, para la calculadora del retiro)
# ----------------------------------------------------------------------------
_SOL_CACHE = {"t": 0, "p": None}


def sol_price_usd():
    """Precio de SOL en USD desde una API pública, con caché de 60 s. None si no hay conexión."""
    if os.environ.get("NO_PRICE_FETCH") == "1":
        return None
    if time.time() - _SOL_CACHE["t"] < 60:
        return _SOL_CACHE["p"]
    import json as _j
    sources = [("https://api.coinbase.com/v2/prices/SOL-USD/spot", lambda d: d["data"]["amount"]),
               ("https://api.kraken.com/0/public/Ticker?pair=SOLUSD", lambda d: list(d["result"].values())[0]["c"][0]),
               ("https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd", lambda d: d["solana"]["usd"])]
    price = None
    for url, pick in sources:
        try:
            price = float(pick(_j.loads(urllib.request.urlopen(url, timeout=4).read())))
            if price > 0:
                break
        except Exception:
            price = None
    _SOL_CACHE.update(t=time.time(), p=price)
    return price

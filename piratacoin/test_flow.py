"""Pruebas del flujo completo de Pirata Coin. Ejecuta: python test_flow.py"""
import io, json, os, re, sys, tempfile, unittest

os.environ["NO_PRICE_FETCH"] = "1"
tmp = tempfile.mkdtemp()
os.environ["DATABASE"] = os.path.join(tmp, "t.db")
import app as A
import core

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 60


def png(n):
    return io.BytesIO(PNG + bytes([n]) * 20), "shot.png"


class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = A.create_app()
        cls.app.config["TESTING"] = True
        with cls.app.app_context():
            core.db().execute("UPDATE settings SET value='0' WHERE key='max_accounts_per_ip'")
            core.db().execute("UPDATE settings SET value='0' WHERE key='min_task_seconds'")
            A._create_user("boss", "adminpass123", admin=True, email="boss@x.com")

    def client(self):
        return self.app.test_client()

    def csrf(self, c, path="/login"):
        r = c.get(path)
        return re.search(r'name="_csrf" value="([^"]+)"', r.get_data(as_text=True)).group(1)

    def cap(self, c):
        """Pide un captcha y devuelve (id, código) leyendo la base de datos del servidor (como haría un humano al verlo)."""
        d = c.get("/captcha/new").get_json()
        with self.app.app_context():
            code = core.db().execute("SELECT code FROM captchas WHERE id=?", (d["id"],)).fetchone()["code"]
        return d["id"], code

    def register(self, name, email, ref=""):
        c = self.client()
        t = self.csrf(c, "/register")
        cid, code = self.cap(c)
        return c, c.post("/register", data={"_csrf": t, "username": name, "email": email, "password": "password123",
                                             "password2": "password123", "accept": "on", "ref": ref,
                                             "captcha_id": cid, "captcha_answer": code}, follow_redirects=True)

    def login(self, email, pw, cap_ok=True):
        c = self.client()
        t = self.csrf(c)
        cid, code = self.cap(c)
        r = c.post("/login", data={"_csrf": t, "email": email, "password": pw, "captcha_id": cid,
                                   "captcha_answer": code if cap_ok else "ZZZZZ"}, follow_redirects=True)
        return c, r

    def post(self, c, path, **data):
        data["_csrf"] = self.csrf(c, "/profile")
        return c.post(path, data=data, follow_redirects=True)

    # ------------------------------------------------------------------
    def test_01_captcha_rules(self):
        c = self.client()
        t = self.csrf(c, "/register")
        r = c.post("/register", data={"_csrf": t, "username": "bot1", "email": "bot1@x.com", "password": "password123",
                                      "password2": "password123", "accept": "on", "captcha_id": "nope", "captcha_answer": "AAAAA"})
        self.assertIn("CAPTCHA no es correcto", r.get_data(as_text=True))
        cid, code = self.cap(c)
        c.post("/register", data={"_csrf": t, "username": "bot1", "email": "bot1@x.com", "password": "password123",
                                  "password2": "password123", "accept": "on", "captcha_id": cid, "captcha_answer": "ZZZZZ"})
        # un captcha ya usado no vale aunque ahora se acierte
        r = c.post("/register", data={"_csrf": t, "username": "bot1", "email": "bot1@x.com", "password": "password123",
                                      "password2": "password123", "accept": "on", "captcha_id": cid, "captcha_answer": code})
        self.assertIn("CAPTCHA no es correcto", r.get_data(as_text=True))
        # login con captcha malo
        _, r = self.login("boss@x.com", "adminpass123", cap_ok=False)
        self.assertIn("CAPTCHA no es correcto", r.get_data(as_text=True))
        # el código no está en la página ni en la cookie
        self.assertNotIn(code, c.get("/register").get_data(as_text=True))

    def test_02_unique_email(self):
        c, r = self.register("ana", "Ana.Perez+a@gmail.com")
        self.assertIn("Cuenta creada", r.get_data(as_text=True))
        _, r = self.register("ana2", "anaperez+otra@gmail.com")
        self.assertIn("Solo se permite una cuenta por correo", r.get_data(as_text=True))

    def test_03_full_money_flow(self):
        # anunciante con referente: ref -> ana ; trabajador luis invitado por ref
        adv, _ = self.register("adv", "adv@x.com")
        wk, _ = self.register("luis", "luis@x.com", ref="adv")
        wk2, _ = self.register("pepe", "pepe@x.com")
        boss, _ = self.login("boss@x.com", "adminpass123")
        with self.app.app_context():
            uid = lambda n: core.db().execute("SELECT id FROM users WHERE username=?", (n,)).fetchone()["id"]
            with core.tx():
                core.add_ledger(uid("adv"), "ads", "admin_adjust", 50 * core.MICRO, note="t")
        # el precio lo fija el servidor, aunque el navegador mande otro
        r = self.post(adv, "/ads/new", platform="tiktok", action="like", url="https://vm.tiktok.com/x", quantity="10", price="9")
        self.assertIn("acortados", r.get_data(as_text=True))
        r = self.post(adv, "/ads/new", platform="tiktok", action="like", url="https://www.instagram.com/p/AAA/", quantity="10")
        self.assertIn("otra red", r.get_data(as_text=True))
        self.assertEqual(adv.post("/ads/new", data={"_csrf": self.csrf(adv, "/profile"), "platform": "tiktok", "action": "negative_comment",
                                                    "url": "https://tiktok.com/@a/video/1", "quantity": "10"}).status_code, 400)
        r = self.post(adv, "/ads/new", platform="tiktok", action="like", url="https://www.tiktok.com/@a/video/123", quantity="10", price="9")
        with self.app.app_context():
            t = core.db().execute("SELECT * FROM tasks").fetchone()
            self.assertEqual(t["price"], 5000)
            self.assertEqual(t["status"], "review")
            self.assertEqual(core.db().execute("SELECT balance_ads FROM users WHERE username='adv'").fetchone()[0], 50 * core.MICRO - 50000)
            tid = t["id"]
        self.post(boss, f"/admin/tasks/{tid}/approve")
        # sin cuenta social verificada no puede empezar
        r = self.post(wk, f"/tasks/{tid}/start")
        self.assertIn("vincula tu cuenta", r.get_data(as_text=True))
        t_ = self.csrf(wk, "/profile")
        r = wk.post("/profile/social", data={"_csrf": t_, "platform": "tiktok", "handle": "luis_tt", "proof": png(1)},
                    content_type="multipart/form-data", follow_redirects=True)
        self.assertIn("enviada a revisión", r.get_data(as_text=True))
        r = self.post(wk, f"/tasks/{tid}/start")
        self.assertIn("no está verificada", r.get_data(as_text=True))
        with self.app.app_context():
            aid = core.db().execute("SELECT id FROM social_accounts").fetchone()["id"]
        self.post(boss, f"/admin/accounts/{aid}/verify")
        self.post(wk, f"/tasks/{tid}/start")
        t_ = self.csrf(wk, "/profile")
        r = wk.post(f"/tasks/{tid}/submit", data={"_csrf": t_, "screenshot": png(2)}, content_type="multipart/form-data", follow_redirects=True)
        self.assertIn("Captura enviada", r.get_data(as_text=True))
        with self.app.app_context():
            sid = core.db().execute("SELECT id FROM submissions").fetchone()["id"]
        self.post(boss, f"/admin/reviews/{sid}", op="approve")
        with self.app.app_context():
            d = core.db()
            g = lambda n: d.execute("SELECT balance_earn FROM users WHERE username=?", (n,)).fetchone()[0]
            self.assertEqual(g("luis"), 3000)   # 60 % de 0,005
            self.assertEqual(g("adv"), 250)     # 5 % de invitación al referente
            pool = lambda p: d.execute("SELECT COALESCE(SUM(amount),0) FROM pool_ledger WHERE pool=?", (p,)).fetchone()[0]
            self.assertEqual((pool("company"), pool("admins"), pool("security"), pool("game")), (1000, 250, 250, 250))
            self.assertEqual(g("luis") + g("adv") + pool("company") + pool("admins") + pool("security") + pool("game"), 5000)
        # la tarea ya no aparece para luis
        self.assertNotIn(f"/tasks/{tid}\"", wk.get("/tasks").get_data(as_text=True))
        # animación de recompensa una sola vez
        self.assertIn("reward-overlay", wk.get("/dashboard").get_data(as_text=True))
        self.assertNotIn("reward-overlay", wk.get("/dashboard").get_data(as_text=True))

    def test_04_no_referrer_goes_to_company(self):
        bp = {i["key"]: i["bp"] for i in self.app.test_request_context() and []} or None
        parts = core.compute_split(10_000, {"worker": 6500, "company": 2000, "referral": 500, "admins": 500, "security": 500}, False)
        self.assertEqual(parts["referral"], 0)
        self.assertEqual(parts["company"], 2500)
        self.assertEqual(sum(parts.values()), 10_000)
        odd = core.compute_split(7, {"worker": 6500, "company": 2000, "referral": 500, "admins": 500, "security": 500}, True)
        self.assertEqual(sum(odd.values()), 7)

    def test_05_withdraw_fee(self):
        c, _ = self.register("wdraw", "wd@x.com")
        with self.app.app_context():
            uid = core.db().execute("SELECT id FROM users WHERE username='wdraw'").fetchone()["id"]
            with core.tx():
                core.add_ledger(uid, "earn", "admin_adjust", 10 * core.MICRO, note="t")
        t = self.csrf(c, "/profile")
        c.post("/profile/wallet", data={"_csrf": t, "network": "sol", "wallet": "2tczM4pxSTvz5AnHaAwnnGZQKSNZEpT94aXNjyt9243Q", "password": "password123"})
        cid, code = self.cap(c)
        r = c.post("/withdraw", data={"_csrf": t, "amount": "1", "captcha_id": cid, "captcha_answer": code}, follow_redirects=True)
        self.assertIn("retiro mínimo", r.get_data(as_text=True))
        cid, code = self.cap(c)
        r = c.post("/withdraw", data={"_csrf": t, "amount": "10", "captcha_id": cid, "captcha_answer": "QQQQQ"}, follow_redirects=True)
        self.assertIn("CAPTCHA no es correcto", r.get_data(as_text=True))
        cid, code = self.cap(c)
        r = c.post("/withdraw", data={"_csrf": t, "amount": "10", "captcha_id": cid, "captcha_answer": code}, follow_redirects=True)
        self.assertIn("recibirás $9.00", r.get_data(as_text=True))
        with self.app.app_context():
            w = core.db().execute("SELECT * FROM withdrawals").fetchone()
            self.assertEqual((w["amount"], w["fee"], w["net"]), (10_000_000, 1_000_000, 9_000_000))
            self.assertEqual(core.db().execute("SELECT balance_earn FROM users WHERE username='wdraw'").fetchone()[0], 0)
            wid = w["id"]
        boss, _ = self.login("boss@x.com", "adminpass123")
        self.post(boss, f"/admin/withdrawals/{wid}/reject", reason="prueba")
        with self.app.app_context():   # rechazo devuelve el bruto completo
            self.assertEqual(core.db().execute("SELECT balance_earn FROM users WHERE username='wdraw'").fetchone()[0], 10_000_000)

    def test_06_deposit_no_fee_and_admin_pages(self):
        c, _ = self.register("dep", "dep@x.com")
        boss, _ = self.login("boss@x.com", "adminpass123")
        tx_ = "0x" + "a" * 64
        self.post(c, "/deposit", network="bsc", amount="25", txid=tx_)
        with self.app.app_context():
            did = core.db().execute("SELECT id FROM deposits").fetchone()["id"]
        self.post(boss, f"/admin/deposits/{did}/approve")
        with self.app.app_context():
            self.assertEqual(core.db().execute("SELECT balance_ads FROM users WHERE username='dep'").fetchone()[0], 25_000_000)
        for p in ["", "reviews", "accounts", "tasks", "withdrawals", "deposits", "users", "prices", "distribution", "pools",
                  "links", "crew", "support", "settings", "audit"]:
            self.assertEqual(boss.get(f"/admin/{p}").status_code, 200, p)
        self.assertEqual(c.get("/admin/").status_code, 404)

    def test_07_admin_edits(self):
        boss, _ = self.login("boss@x.com", "adminpass123")
        r = self.post(boss, "/admin/distribution", pct__worker="60", pct__company="20", pct__referral="5", pct__admins="5", pct__security="5", note="x")
        self.assertIn("suman 95%", r.get_data(as_text=True))
        self.post(boss, "/admin/distribution", pct__worker="70", pct__company="15", pct__referral="5", pct__admins="5", pct__security="5", note="x")
        with self.app.app_context():
            self.assertEqual({i["key"]: i["bp"] for i in core.active_distribution()}["worker"], 7000)
        self.post(boss, "/admin/distribution", pct__worker="65", pct__company="20", pct__referral="5", pct__admins="5", pct__security="5", note="vuelve")
        self.assertIn("Reservar", c0 := self.client().get("/").get_data(as_text=True)) or None
        home = self.client().get("/").get_data(as_text=True)
        self.assertIn("Michel Díaz", home); self.assertIn("Distribución del Tesoro".upper(), home.upper())

    # ------------------------------------------------------------------ juego
    def test_08_game(self):
        import game
        anon = self.client()
        self.assertEqual(anon.get("/juego").status_code, 302)                 # sin cuenta no se juega
        self.assertEqual(anon.get("/api/game/state").status_code, 401)
        home = anon.get("/").get_data(as_text=True)
        self.assertIn('id="juego"', home)
        with self.app.app_context():
            core.db().execute("DELETE FROM rate_events")      # límite de altas por IP: aquí no es lo que se prueba
        a, _ = self.register("pira1", "pira1@x.com")
        b, _ = self.register("pira2", "pira2@x.com")
        page = a.get("/juego").get_data(as_text=True)
        self.assertIn('data-user="pira1"', page)
        self.assertNotIn("testPanel", page)
        self.assertNotIn(".png", page)
        tok = self.csrf(a, "/profile")
        with self.app.app_context():
            ids = {n: core.db().execute("SELECT id FROM users WHERE username=?", (n,)).fetchone()["id"] for n in ("pira1", "pira2")}
            base = game.fund_micros(core.db())
            with core.tx() as d:                                              # el fondo llega justo a la lluvia
                core.add_pool("game", game.GAME_RAIN_MICROS - base % game.GAME_RAIN_MICROS if base % game.GAME_RAIN_MICROS else game.GAME_RAIN_MICROS, "test")
        st = a.get("/api/game/state").get_json()
        self.assertEqual(len(st["rains"]), 1)
        self.assertEqual(len(st["rains"][0]["chests"]), 10)
        with self.app.app_context():
            self.assertLess(game.fund_micros(core.db()), game.GAME_RAIN_MICROS)   # el dinero quedó reservado
        sid = st["rains"][0]["chests"][0]["sid"]
        r1 = a.post("/api/game/claim", data={"_csrf": tok, "sid": sid}).get_json()
        self.assertTrue(r1["ok"] and not r1["taken"] and r1["held"] == 1000)
        tokb = self.csrf(b, "/profile")
        r2 = b.post("/api/game/claim", data={"_csrf": tokb, "sid": sid}).get_json()
        self.assertTrue(r2["taken"])                                          # solo el primero se lo lleva
        d1 = a.post("/api/game/deposit", data={"_csrf": tok}).get_json()
        self.assertFalse(d1["ok"]); self.assertTrue(d1["hot"])                # botín caliente 45 s
        with self.app.app_context():                                          # pasan 45 s
            core.db().execute("UPDATE game_chests SET claimed_at = claimed_at - 60 WHERE status='held'")
        d2 = a.post("/api/game/deposit", data={"_csrf": tok}).get_json()
        self.assertEqual(d2["deposited"], 1000)
        with self.app.app_context():
            bal = core.db().execute("SELECT balance_earn FROM users WHERE id=?", (ids["pira1"],)).fetchone()[0]
            self.assertEqual(bal, 1000)
            self.assertEqual(core.db().execute("SELECT COUNT(*) FROM ledger WHERE kind='game'").fetchone()[0], 1)
        # barco hundido: la bodega vuelve al fondo
        sid2 = st["rains"][0]["chests"][1]["sid"]
        b.post("/api/game/claim", data={"_csrf": tokb, "sid": sid2})
        with self.app.app_context():
            before = game.fund_micros(core.db())
        lost = b.post("/api/game/lost", data={"_csrf": tokb}).get_json()
        self.assertEqual(lost["lost"], 1000)
        with self.app.app_context():
            self.assertEqual(game.fund_micros(core.db()), before + 1000)
        # sin CSRF no se puede
        self.assertEqual(a.post("/api/game/claim", data={"sid": sid2}).status_code, 400)
        # caducidad: los cofres sin reclamar vuelven al fondo
        with self.app.app_context():
            core.db().execute("UPDATE game_rains SET expires_at = 1")
            before = game.fund_micros(core.db())
        a.get("/api/game/state")
        with self.app.app_context():
            self.assertEqual(core.db().execute("SELECT COUNT(*) FROM game_chests WHERE status='open'").fetchone()[0], 0)
            self.assertGreater(game.fund_micros(core.db()), before)
        # el administrador no puede sacar dinero del Fondo del Mar como si fuera de la empresa
        import services
        self.assertFalse(services.pool_payout("game", 1, "x")[0])
        # juego cerrado
        with self.app.app_context():
            core.db().execute("UPDATE settings SET value='0' WHERE key='game_enabled'")
        self.assertEqual(a.get("/api/game/state").status_code, 403)
        with self.app.app_context():
            core.db().execute("UPDATE settings SET value='1' WHERE key='game_enabled'")


if __name__ == "__main__":
    unittest.main(verbosity=2)

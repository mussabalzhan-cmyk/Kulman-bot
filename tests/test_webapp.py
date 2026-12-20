"""Тесты API Mini App: подпись Telegram, дедлайны, забота, стена, питомец, ИИ офлайн."""
import json
import os
import sys
import time
import unittest

os.environ["DB_PATH"] = ":memory:"
os.environ["BOT_TOKEN"] = "123456:TEST"
for _k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "AI_ENABLED", "AI_PROVIDER", "AI_MODEL",
           "GEMINI_API_KEY", "GOOGLE_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY"):
    os.environ.pop(_k, None)
os.environ.pop("DEV_USER_ID", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from starlette.testclient import TestClient  # noqa: E402

from bot import db, rewards  # noqa: E402
from bot.webapp.auth import sign_init_data, verify_init_data  # noqa: E402
from bot.webapp.server import create_app  # noqa: E402

TOKEN = "123456:TEST"


def init_data(uid: int, token: str = TOKEN, age: int = 0) -> str:
    return sign_init_data({"auth_date": str(int(time.time()) - age), "query_id": "AAA",
                           "user": json.dumps({"id": uid, "first_name": "Тест"})}, token)


class AuthTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(verify_init_data(init_data(5), TOKEN)["id"], 5)

    def test_wrong_token_or_tampered(self):
        self.assertIsNone(verify_init_data(init_data(5, "999:OTHER"), TOKEN))
        self.assertIsNone(verify_init_data(init_data(5).replace("%3A+5%2C", "%3A+6%2C"), TOKEN))
        self.assertIsNone(verify_init_data("", TOKEN))
        self.assertIsNone(verify_init_data("garbage", TOKEN))

    def test_expired(self):
        self.assertIsNone(verify_init_data(init_data(5, age=3 * 86400), TOKEN))


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(create_app(None))

    def call(self, method, path, uid=10, **kw):
        r = self.client.request(method, "/api" + path, headers={"X-Init-Data": init_data(uid)}, **kw)
        return r

    def ok(self, method, path, uid=10, **kw):
        r = self.call(method, path, uid, **kw)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_01_unauthorized(self):
        self.assertEqual(self.client.get("/api/bootstrap").status_code, 401)
        r = self.client.get("/api/bootstrap", headers={"X-Init-Data": init_data(1, "999:OTHER")})
        self.assertEqual(r.status_code, 401)

    def test_02_index_and_static(self):
        self.assertIn("Кульман", self.client.get("/").text)
        r = self.client.get("/static/js/app.js")
        self.assertEqual(r.status_code, 200)
        self.assertIn("javascript", r.headers["content-type"])
        self.assertEqual(r.headers["cache-control"], "no-cache")
        self.assertEqual(self.client.get("/static/vendor/htm-preact-standalone.js").status_code, 200)

    def test_03_deadline_flow(self):
        boot = self.ok("GET", "/bootstrap")
        self.assertIsNone(boot["next"])
        self.assertEqual(boot["pet"]["coins"], rewards.REWARDS["welcome"])
        due = int(time.time()) + 10 * 86400
        d = self.ok("POST", "/deadlines", json={"title": "Курсовой", "kind": "project", "due": due, "stages": True})["item"]
        self.assertEqual(d["stages_total"], 8)
        self.assertTrue(all(s["due"] <= due for s in d["stages"]))
        # чужой пользователь не видит и не меняет
        self.assertEqual(self.call("GET", f"/deadlines/{d['id']}", uid=99).status_code, 404)
        self.assertEqual(self.call("PATCH", f"/deadlines/{d['id']}", uid=99, json={"status": "done"}).status_code, 404)
        st = d["stages"][0]
        r = self.ok("PATCH", f"/stages/{st['id']}", json={"done": True})
        self.assertEqual(r["gained"], rewards.REWARDS["stage"])
        r = self.ok("PATCH", f"/stages/{st['id']}", json={"done": True})
        self.assertEqual(r["gained"], 0)  # повторно не начисляется
        r = self.ok("PATCH", f"/deadlines/{d['id']}", json={"status": "done"})
        self.assertEqual(r["gained"], rewards.REWARDS["deadline"] + rewards.REWARDS["deadline_ontime"])
        self.assertIn("first_done", [a["code"] for a in r.get("unlocked", [])])
        self.ok("PATCH", f"/deadlines/{d['id']}", json={"status": "todo"})
        r = self.ok("PATCH", f"/deadlines/{d['id']}", json={"status": "done"})
        self.assertEqual(r["gained"], 0)  # нельзя «фармить» сдачу
        self.assertEqual(self.call("POST", "/deadlines", json={"title": "", "due": due}).status_code, 400)
        self.assertEqual(self.call("POST", "/deadlines", json={"title": "x"}).status_code, 400)

    def test_04_checkin_journal_water(self):
        r = self.ok("POST", "/checkins", json={"stress": 5, "energy": 1, "sleep": 4, "meals": 1})
        self.assertTrue(r["support"])
        self.assertEqual(set(r["tips"]), {"breath", "sleep", "rest", "food"})
        self.assertEqual(r["gained"], rewards.REWARDS["checkin"])
        self.assertEqual(self.ok("POST", "/checkins", json={"stress": 2, "energy": 4})["gained"], 0)
        for _ in range(8):
            w = self.ok("POST", "/water", json={"delta": 1})
        self.assertEqual(w["water"], 8)
        self.assertIn("water_8", [a["code"] for a in w.get("unlocked", [])])
        j = self.ok("POST", "/journal", json={"text": "Сегодня был просмотр", "mood": 4, "tags": ["просмотр"]})
        self.assertFalse(j["support"])
        items = self.ok("GET", "/journal")["items"]
        self.assertEqual(items[0]["tags"], ["просмотр"])
        self.assertTrue(self.ok("POST", "/journal", json={"text": "не хочу жить"})["support"])

    def test_05_wall_is_anonymous(self):
        self.ok("POST", "/wall", uid=21, json={"text": "Устал от макета", "mood": "tired"})
        items = self.ok("GET", "/wall", uid=22)["items"]
        post = items[0]
        self.assertNotIn("user_id", post)
        self.assertFalse(post["mine"])
        self.assertEqual(self.ok("POST", f"/wall/{post['id']}/hug", uid=22)["gained"], rewards.REWARDS["support"])
        self.ok("POST", f"/wall/{post['id']}/hug", uid=22)
        self.assertEqual(self.ok("GET", "/wall", uid=22)["items"][0]["hugs"], 1)
        self.ok("POST", f"/wall/{post['id']}/reply", uid=22, json={"text": "Держись!"})
        self.assertEqual(self.call("POST", f"/wall/{post['id']}/delete", uid=22).status_code, 403)
        for uid in (23, 24, 25):
            self.ok("POST", f"/wall/{post['id']}/report", uid=uid)
        self.assertEqual(self.ok("GET", "/wall", uid=22)["items"], [])  # скрыто после 3 жалоб

    def test_06_pet_and_shop(self):
        p = self.ok("GET", "/pet", uid=30)
        self.assertNotIn("unlocked", p)  # список достижений не путается с новыми
        self.assertEqual(len(p["achievements"]), len(rewards.ACHIEVEMENTS))
        self.assertEqual(self.call("POST", "/pet/buy", uid=30, json={"item": "hat_crown"}).status_code, 400)
        r = self.ok("POST", "/pet/buy", uid=30, json={"item": "face_blush"})
        self.assertEqual(r["coins"], rewards.REWARDS["welcome"] - 15)
        r = self.ok("POST", "/pet/equip", uid=30, json={"item": "face_blush", "on": True})
        self.assertEqual(r["pet"]["equipped"], ["face_blush"])
        self.assertIn("stylist", [a["code"] for a in r.get("unlocked", [])])
        self.ok("POST", "/pet/feed", uid=30)
        self.ok("POST", "/pet/rename", uid=30, json={"name": "Макетик", "color": "mint"})
        self.assertEqual(self.ok("GET", "/pet", uid=30)["pet"]["name"], "Макетик")
        self.assertEqual(self.call("POST", "/pet/dance", uid=30).status_code, 400)

    def test_07_pet_never_drops_below_floor(self):
        db.ensure_user(31, 31, "P")
        rewards.pet_state(31)
        db.ex("UPDATE pets SET updated_at=? WHERE user_id=?", (db.now() - 30 * 86400, 31))
        st = rewards.pet_state(31)
        self.assertTrue(all(st[k] >= rewards.FLOOR for k in ("hunger", "joy", "energy")))

    def test_08_checklists(self):
        tpl = self.ok("GET", "/checklists", uid=40)["templates"]
        self.assertIn("review", [t["key"] for t in tpl])
        c = self.ok("POST", "/checklists", uid=40, json={"template": "review"})["item"]
        self.assertGreater(len(c["items"]), 5)
        item = c["items"][0]
        c = self.ok("PATCH", f"/checklist-items/{item['id']}", uid=40, json={"checked": True})["item"]
        self.assertTrue(c["items"][0]["checked"])
        self.assertEqual(self.call("PATCH", f"/checklist-items/{item['id']}", uid=41, json={"checked": False}).status_code, 404)
        c = self.ok("POST", f"/checklists/{c['id']}/reset", uid=40)["item"]
        self.assertFalse(any(i["checked"] for i in c["items"]))

    def test_09_subject_and_syllabus(self):
        db.ensure_user(50, 50, "S")
        sid = db.add_subject(50, "Архитектурное проектирование", 8)
        db.set_user(50, sem_start="2026-09-01")
        db.update_subject(50, sid, syllabus_text="7 | Эскиз | РК1, просмотр\nКритерии оценивания: концепция 30 баллов")
        s = self.ok("PATCH", f"/subjects/{sid}", uid=50, json={"rk1": 80, "rk2": "90"})["item"]
        self.assertEqual(s["admission"], 85)
        self.assertTrue(s["needed"])
        full = self.ok("GET", f"/subjects/{sid}", uid=50)["item"]
        self.assertEqual(full["checkpoints"][0]["title"], "РК1")
        self.assertTrue(full["criteria"])
        self.assertEqual(self.call("PATCH", f"/subjects/{sid}", uid=50, json={"rk1": "abc"}).status_code, 400)
        self.assertEqual(self.call("GET", f"/subjects/{sid}", uid=51).status_code, 404)

    def test_10_ai_offline_and_zombie(self):
        r = self.ok("POST", "/ai/review", uid=60, json={"project": {"title": "Библиотека", "concept": "Дом-книга у парка"}})
        self.assertFalse(r["ai"])
        self.assertIn("1.", r["text"])
        self.assertEqual(self.call("POST", "/ai/review", uid=60, json={"project": {}}).status_code, 400)
        r = self.ok("POST", "/ai/defense", uid=60, json={"project": {"title": "x"}, "messages": []})
        self.assertIn("Вопрос 1", r["text"])
        self.assertEqual(self.call("POST", "/ai/hack", uid=60, json={}).status_code, 404)
        photo = "data:image/jpeg;base64,/9j/4AAQSkZJRg=="
        r = self.ok("POST", "/ai/review", uid=60, json={"project": {}, "images": [photo]})  # офлайн: фото вместо описания
        self.assertIn("1.", r["text"])
        self.assertEqual(self.call("POST", "/ai/review", uid=60, json={"project": {}, "images": ["мусор"]}).status_code, 400)
        self.assertEqual(self.call("POST", "/ai/defense", uid=60, json={"project": {}, "images": [photo] * 4}).status_code, 400)
        z = self.ok("POST", "/zombie", uid=60, json={"on": True, "hours": 3})
        self.assertGreater(z["zombie_until"], time.time() + 2 * 3600)
        self.assertIn("zombie", [a["code"] for a in z.get("unlocked", [])])
        self.ok("POST", "/zombie", uid=60, json={"on": False})
        self.assertIsNone(db.get_user(60)["zombie_until"])

    def test_11_theme_settings(self):
        boot = self.ok("GET", "/bootstrap", uid=70)
        self.assertEqual((boot["user"]["theme"], boot["user"]["accent"]), ("auto", "blue"))
        self.ok("POST", "/settings", uid=70, json={"theme": "midnight", "accent": "pink"})
        boot = self.ok("GET", "/bootstrap", uid=70)
        self.assertEqual((boot["user"]["theme"], boot["user"]["accent"]), ("midnight", "pink"))
        self.ok("POST", "/settings", uid=70, json={"theme": "<script>", "accent": "neon"})  # мусор игнорируется
        self.assertEqual(db.get_user(70)["theme"], "midnight")

    def test_12_species_and_food(self):
        p = self.ok("GET", "/pet", uid=80)
        self.assertIn("panda", p["species"])
        self.assertTrue(p["foods"])
        r = self.ok("POST", "/pet/rename", uid=80, json={"name": "Бао", "species": "panda"})
        self.assertEqual((r["pet"]["species"], r["pet"]["favorite"]), ("panda", "bamboo"))
        self.ok("POST", "/pet/rename", uid=80, json={"name": "Бао", "species": "unicorn"})
        self.assertEqual(self.ok("GET", "/pet", uid=80)["pet"]["species"], "panda")
        db.ex("UPDATE pets SET hunger=20 WHERE user_id=80")
        coins = rewards.balance(80)
        r = self.ok("POST", "/pet/feed", uid=80, json={"food": "bamboo"})
        self.assertEqual(r["reaction"], "love")
        self.assertEqual(rewards.balance(80), coins - rewards.FOODS["bamboo"][2])
        r = self.ok("POST", "/pet/feed", uid=80, json={"food": "broccoli"})
        self.assertEqual(r["reaction"], "yuck")
        # два быстрых кормления подряд — оба списывают монеты
        before = rewards.balance(80)
        self.ok("POST", "/pet/feed", uid=80, json={"food": "apple"})
        self.ok("POST", "/pet/feed", uid=80, json={"food": "apple"})
        self.assertEqual(rewards.balance(80), before - 4)
        self.assertEqual(self.call("POST", "/pet/feed", uid=80, json={"food": "rock"}).status_code, 400)
        for action in ("tickle", "wash", "pat"):
            self.ok("POST", f"/pet/{action}", uid=80)

    def test_13_game_rewards_capped(self):
        total = 0
        for _ in range(10):
            total += self.ok("POST", "/pet/game", uid=90, json={"game": "tower", "score": 40})["earned"]
        self.assertEqual(total, rewards.GAME_DAILY_CAP)
        r = self.ok("POST", "/pet/game", uid=90, json={"game": "memory", "score": 30})
        self.assertEqual(r["earned"], 0)
        self.assertEqual(self.ok("POST", "/pet/game", uid=91, json={"game": "catch", "score": 3})["earned"], 0)
        self.assertEqual(self.ok("POST", "/pet/game", uid=91, json={"game": "catch", "score": 9999})["earned"],
                         rewards.GAME_DAILY_CAP)  # очки обрезаются, монеты — по лимиту
        self.assertEqual(self.ok("POST", "/pet/game", uid=92, json={"game": "cheat", "score": 100})["earned"], 0)

    def test_14_static_new_modules(self):
        for f in ("theme.js", "settings.js", "sound.js", "pets.js", "games.js"):
            self.assertEqual(self.client.get(f"/static/js/{f}").status_code, 200, f)


if __name__ == "__main__":
    unittest.main()

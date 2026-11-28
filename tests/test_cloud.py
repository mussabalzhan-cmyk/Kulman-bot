"""Хранение базы в Telegram (bot/cloud_store.py) и настройки облачного хостинга — без сети."""
import asyncio
import os
import sqlite3
import sys
import tempfile
import unittest
from types import SimpleNamespace

os.environ.setdefault("DB_PATH", ":memory:")
os.environ.setdefault("BOT_TOKEN", "123456:TEST")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from telegram.error import BadRequest, Forbidden  # noqa: E402

from bot import cloud_store, db  # noqa: E402

CHAT = 555


class FakeBot:
    def __init__(self, pinned=None, chat_error=None):
        self.pinned = pinned
        self.chat_error = chat_error
        self.calls = []
        self.files = {}
        self.next_id = 100

    async def get_chat(self, chat_id):
        if self.chat_error:
            raise self.chat_error
        return SimpleNamespace(id=chat_id, pinned_message=self.pinned)

    async def get_file(self, file_id):
        data = self.files[file_id]

        async def download():
            return bytearray(data)
        return SimpleNamespace(download_as_bytearray=download)

    async def send_document(self, chat_id, document, filename, caption, disable_notification):
        self.next_id += 1
        self.calls.append(("send", chat_id, filename, document.read()))
        return SimpleNamespace(message_id=self.next_id)

    async def pin_chat_message(self, chat_id, message_id, disable_notification):
        self.calls.append(("pin", chat_id, message_id))

    async def edit_message_media(self, chat_id, message_id, media):
        self.calls.append(("edit", chat_id, message_id, media.media.input_file_content))


def pinned_doc(message_id, file_id, name="kulman-data-20261128-1800.db"):
    return SimpleNamespace(message_id=message_id,
                           document=SimpleNamespace(file_id=file_id, file_name=name))


class CloudStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "data", "bot.db")
        self.saved = (cloud_store.CLOUD_BACKUP_CHAT_ID, cloud_store.DB_PATH)
        cloud_store.CLOUD_BACKUP_CHAT_ID = CHAT
        cloud_store.DB_PATH = self.db_path
        cloud_store._state.update(message_id=None, saved_changes=None, enabled=False, restored=False)
        db.ensure_user(4242, 4242, "Облако")

    def tearDown(self):
        cloud_store.CLOUD_BACKUP_CHAT_ID, cloud_store.DB_PATH = self.saved
        cloud_store._state.update(message_id=None, saved_changes=None, enabled=False, restored=False)
        self.tmp.cleanup()

    def run_(self, coro):
        return asyncio.run(coro)

    def test_first_save_sends_and_pins_then_edits_in_place(self):
        bot = FakeBot()
        self.assertEqual(self.run_(cloud_store.restore(bot)), "empty")
        self.assertTrue(self.run_(cloud_store.save(bot, force=True)))
        kinds = [c[0] for c in bot.calls]
        self.assertEqual(kinds, ["send", "pin"])
        self.assertTrue(bot.calls[0][3].startswith(cloud_store.SQLITE_MAGIC))
        # без изменений — ничего не отправляем
        self.assertFalse(self.run_(cloud_store.save(bot)))
        self.assertEqual(len(bot.calls), 2)
        # после изменения — заменяем файл в том же сообщении
        db.ensure_user(4243, 4243, "Ещё")
        self.assertTrue(self.run_(cloud_store.save(bot)))
        self.assertEqual(bot.calls[-1][0], "edit")
        self.assertEqual(bot.calls[-1][2], 101)

    def test_restore_downloads_pinned_database(self):
        snapshot = cloud_store._snapshot()
        bot = FakeBot(pinned=pinned_doc(77, "F1"))
        bot.files["F1"] = snapshot
        self.assertEqual(self.run_(cloud_store.restore(bot)), "restored")
        c = sqlite3.connect(self.db_path)
        try:
            names = [r[0] for r in c.execute("SELECT name FROM users WHERE id=4242")]
        finally:
            c.close()
        self.assertEqual(names, ["Облако"])
        # дальше сохраняем в то же закреплённое сообщение
        db.ensure_user(4244, 4244, "Новый")
        self.assertTrue(self.run_(cloud_store.save(bot)))
        self.assertEqual(bot.calls[-1][:3], ("edit", CHAT, 77))

    def test_existing_local_database_is_kept(self):
        os.makedirs(os.path.dirname(self.db_path))
        with open(self.db_path, "wb") as f:
            f.write(b"local")
        bot = FakeBot(pinned=pinned_doc(77, "F1"))
        self.assertEqual(self.run_(cloud_store.restore(bot)), "local")
        with open(self.db_path, "rb") as f:
            self.assertEqual(f.read(), b"local")

    def test_foreign_pinned_message_is_not_overwritten(self):
        bot = FakeBot(pinned=SimpleNamespace(message_id=5, document=None))
        self.assertEqual(self.run_(cloud_store.restore(bot)), "empty")
        self.run_(cloud_store.save(bot, force=True))
        self.assertEqual(bot.calls[0][0], "send")  # новое сообщение, чужое закреплённое не трогаем

    def test_not_a_database_is_rejected(self):
        bot = FakeBot(pinned=pinned_doc(77, "F1"))
        bot.files["F1"] = b"hello"
        self.assertEqual(self.run_(cloud_store.restore(bot)), "bad-file")
        self.assertFalse(os.path.exists(self.db_path))

    def test_no_chat_access_disables_saving(self):
        bot = FakeBot(chat_error=Forbidden("bot was blocked by the user"))
        self.assertEqual(self.run_(cloud_store.restore(bot)), "no-chat")
        self.assertFalse(self.run_(cloud_store.save(bot, force=True)))
        self.assertEqual(bot.calls, [])

    def test_deleted_message_falls_back_to_new_one(self):
        bot = FakeBot(pinned=pinned_doc(77, "F1"))
        os.makedirs(os.path.dirname(self.db_path))
        with open(self.db_path, "wb") as f:
            f.write(b"x")

        async def gone(*a, **kw):
            raise BadRequest("Message to edit not found")
        bot.edit_message_media = gone
        self.run_(cloud_store.restore(bot))
        self.assertTrue(self.run_(cloud_store.save(bot, force=True)))
        self.assertEqual([c[0] for c in bot.calls], ["send", "pin"])

    def test_disabled_without_chat_id(self):
        cloud_store.CLOUD_BACKUP_CHAT_ID = 0
        self.assertEqual(self.run_(cloud_store.restore(FakeBot())), "off")


class CloudConfigTest(unittest.TestCase):
    def load(self, env):
        import importlib
        import pathlib
        from unittest import mock

        from bot import config
        keys = ["PORT", "RENDER", "RENDER_EXTERNAL_URL", "KOYEB_PUBLIC_DOMAIN", "KOYEB_APP_NAME",
                "WEBAPP_URL", "WEBAPP_HOST", "WEBAPP_PORT", "KEEPALIVE_URL"]
        old = {k: os.environ.get(k) for k in keys}
        try:
            for k in keys:
                os.environ.pop(k, None)
            os.environ.update(env)
            # .env на диске не должен влиять на тест
            with mock.patch.object(pathlib.Path, "exists", return_value=False):
                return importlib.reload(config)
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def tearDown(self):
        import importlib

        from bot import config
        importlib.reload(config)

    def test_render(self):
        c = self.load({"PORT": "10000", "RENDER": "true",
                       "RENDER_EXTERNAL_URL": "https://kulman-bot.onrender.com"})
        self.assertEqual((c.WEBAPP_HOST, c.WEBAPP_PORT), ("0.0.0.0", 10000))
        self.assertEqual(c.WEBAPP_URL, "https://kulman-bot.onrender.com")
        self.assertEqual(c.KEEPALIVE_URL, "https://kulman-bot.onrender.com/health")

    def test_local_defaults(self):
        c = self.load({})
        self.assertEqual((c.WEBAPP_HOST, c.WEBAPP_PORT, c.KEEPALIVE_URL), ("127.0.0.1", 8080, ""))


if __name__ == "__main__":
    unittest.main()

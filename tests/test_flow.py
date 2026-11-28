"""Сквозной тест: прогоняет реальные обработчики через фейковый Telegram API (без сети)."""
import asyncio
import itertools
import json
import os
import sys
import unittest

os.environ["DB_PATH"] = ":memory:"
os.environ["BOT_TOKEN"] = "123456:TEST"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import telegram  # noqa: E402
from telegram import Update  # noqa: E402
from telegram.ext import ExtBot  # noqa: E402

from bot import db, reminders  # noqa: E402
from bot.handlers import core  # noqa: E402
from bot.main import build_app  # noqa: E402
from tests.test_logic import make_docx  # noqa: E402

UID = 111
_ids = itertools.count(1000)
VERBOSE = os.getenv("VERBOSE") == "1"


class FakeBot(ExtBot):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        object.__setattr__(self, "sent", [])
        object.__setattr__(self, "files", {})

    async def _do_post(self, endpoint, data, *args, **kwargs):
        chat = {"id": UID, "type": "private", "first_name": "Студент"}
        if endpoint == "getMe":
            return {"id": 1, "is_bot": True, "first_name": "Bot", "username": "test_bot",
                    "can_join_groups": True, "can_read_all_group_messages": False, "supports_inline_queries": False}
        if endpoint in ("sendMessage", "editMessageText", "sendDocument"):
            self.sent.append((endpoint, data))
            if VERBOSE:
                print(f"\n--- {endpoint} ---\n{data.get('text') or data.get('caption')}")
                if data.get("reply_markup"):
                    rm = data["reply_markup"]
                    rm = json.loads(rm) if isinstance(rm, str) else (rm.to_dict() if hasattr(rm, "to_dict") else rm)
                    for row in rm.get("inline_keyboard", []):
                        print("   [" + "] [".join(b["text"] for b in row) + "]")
            return {"message_id": next(_ids), "date": 0, "chat": chat, "text": data.get("text", "")}
        if endpoint == "getFile":
            return {"file_id": data["file_id"], "file_unique_id": "u", "file_path": "doc/x"}
        return True


def msg(text, entities=None):
    m = {"message_id": next(_ids), "date": 0, "chat": {"id": UID, "type": "private"},
         "from": {"id": UID, "is_bot": False, "first_name": "Студент"}, "text": text}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    return {"update_id": next(_ids), "message": m}


def cb(data):
    return {"update_id": next(_ids), "callback_query": {
        "id": str(next(_ids)), "chat_instance": "c", "data": data,
        "from": {"id": UID, "is_bot": False, "first_name": "Студент"},
        "message": {"message_id": 1, "date": 0, "chat": {"id": UID, "type": "private"}, "text": "x"}}}


def doc(name, file_id):
    return {"update_id": next(_ids), "message": {
        "message_id": next(_ids), "date": 0, "chat": {"id": UID, "type": "private"},
        "from": {"id": UID, "is_bot": False, "first_name": "Студент"},
        "document": {"file_id": file_id, "file_unique_id": file_id, "file_name": name, "file_size": 1000}}}


class FlowTest(unittest.TestCase):
    def test_full_flow(self):
        asyncio.run(self._flow())

    async def _flow(self):
        errors = []
        orig_error = core.on_error

        async def on_error(update, context):
            errors.append(context.error)
            await orig_error(update, context)

        core.on_error = on_error
        bot = FakeBot(token="123456:TEST")
        app = build_app(bot)
        app.error_handlers.clear()
        app.add_error_handler(on_error)

        docx = make_docx(["Силлабус"], [["Неделя", "Тема", "Контроль"],
                                        ["7", "Эскиз", "РК1, просмотр эскиза"],
                                        ["15", "Подача", "РК2, подача планшетов"]])

        async def fake_download(self, *a, **kw):
            if self.file_id == "BACKUP":
                return bytearray(bot.files["backup"])
            return bytearray(docx)

        telegram.File.download_as_bytearray = fake_download

        await app.initialize()

        async def send(u):
            await app.process_update(Update.de_json(u, bot))

        def last_text():
            return bot.sent[-1][1].get("text") or bot.sent[-1][1].get("caption") or ""

        await send(msg("/start"))
        await send(cb("sb:preset"))
        await send(cb("sb:pt:0"))
        await send(cb("sb:pt:6"))
        await send(cb("sb:pok"))
        subs = db.subjects(UID)
        self.assertEqual(len(subs), 2)
        await send(cb("se:sems:2026-09-01"))
        self.assertEqual(db.get_user(UID)["sem_start"], "2026-09-01")

        # быстрое добавление с угадыванием предмета
        await send(msg("Эскиз фасада по проектированию через 10 дней 10:00"))
        self.assertIn("Создать дедлайн", last_text())
        self.assertIn("Архитектурное проектирование", last_text())
        await send(cb("qa:ok"))
        dl = db.active_deadlines(UID)
        self.assertEqual(len(dl), 1)
        self.assertEqual(dl[0]["kind"], "sketch")

        # мастер добавления курсового проекта
        arch = next(s for s in subs if s["name"].startswith("Архитектурное"))
        await send(msg("➕ Добавить"))
        await send(cb(f"ad:s:{arch['id']}"))
        await send(cb("ad:k:project"))
        await send(msg("Курсовой проект: жилой дом"))
        await send(msg("через 3 недели"))
        self.assertIn("Дедлайн добавлен", last_text())
        proj = [d for d in db.active_deadlines(UID) if d["kind"] == "project"][0]
        await send(cb(f"dl:tpl:{proj['id']}"))
        self.assertEqual(len(db.subtasks(proj["id"])), 8)
        st = db.subtasks(proj["id"])[0]
        await send(cb(f"st:t:{st['id']}"))
        self.assertEqual(db.subtasks(proj["id"])[0]["done"], 1)
        await send(cb(f"st:add:{proj['id']}"))
        await send(msg("Фото макета"))
        self.assertEqual(len(db.subtasks(proj["id"])), 9)

        # карточка, приоритет, перенос, заметка
        await send(cb(f"dl:o:{proj['id']}"))
        await send(cb(f"dl:pr:{proj['id']}"))
        self.assertEqual(db.deadline(UID, proj["id"])["priority"], 3)
        await send(cb(f"dl:mv:{proj['id']}"))
        await send(msg("20.12 12:00"))
        self.assertIn("Срок перенесён", last_text())
        await send(cb(f"dl:note:{proj['id']}"))
        await send(msg("Формат А1, масштаб 1:100"))
        self.assertEqual(db.deadline(UID, proj["id"])["notes"], "Формат А1, масштаб 1:100")

        for screen in ("📌 Дедлайны", "📅 Сегодня", "🗓 Неделя", "📚 Предметы", "📊 Оценки",
                       "🕑 Расписание", "📄 Силлабус", "⚙️ Настройки"):
            await send(msg(screen))
        await send(cb("dl:stats"))
        await send(cb("dl:bysub"))
        await send(cb(f"dl:list:s{arch['id']}"))

        # оценки
        await send(cb(f"gr:e:{arch['id']}"))
        await send(msg("85 90"))
        self.assertIn("Сколько нужно на экзамене", last_text())
        await send(msg("85 90 92"))
        self.assertIn("Итог", last_text())
        await send(msg("/calc 80 75"))
        self.assertIn("Нужно на экзамене", last_text())

        # расписание
        await send(cb("sc:add"))
        await send(cb(f"sc:s:{arch['id']}"))
        await send(cb("sc:d:0"))
        await send(msg("09:00-10:50 305"))
        await send(cb("sc:p:1"))
        self.assertEqual(len(db.classes(UID)), 1)

        # настройки
        await send(cb("se:off"))
        await send(cb("se:ot:20160"))
        self.assertIn("20160", db.get_user(UID)["offsets"])
        await send(cb("se:morning"))
        await send(msg("07:30"))
        self.assertEqual(db.get_user(UID)["morning"], "07:30")
        await send(cb("se:ics"))
        self.assertEqual(bot.sent[-1][0], "sendDocument")

        # силлабус
        await send(doc("Силлабус_АП3.docx", "SYL"))
        await send(cb(f"sy:s:{arch['id']}"))
        self.assertIn("Нашёл в силлабусе", last_text())
        await send(cb("sy:ok"))
        self.assertIn("уже прошло", bot.sent[-2][1]["text"])  # РК1 (17 окт) в прошлом — не отмечен
        self.assertIn("Добавлено дедлайнов: <b>1</b>", last_text())
        self.assertEqual(db.subject(UID, arch["id"])["syllabus_file_id"], "SYL")

        # резервная копия и восстановление
        from bot.handlers.backup import make_backup
        bot.files["backup"] = make_backup(UID)
        count_before = len(db.active_deadlines(UID))
        await send(doc("kazgasa_backup.json", "BACKUP"))
        await send(cb("bk:ok"))
        self.assertIn("Восстановлено", last_text())
        self.assertEqual(len(db.active_deadlines(UID)), count_before)
        # после восстановления ID меняются
        proj = [d for d in db.active_deadlines(UID) if d["kind"] == "project"][0]
        self.assertEqual(len(db.subtasks(proj["id"])), 9)

        # напоминания: сдвигаем срок эскиза на «через 2 часа»
        sketch = [d for d in db.active_deadlines(UID) if d["kind"] == "sketch"][0]
        db.ex("UPDATE deadlines SET due_at=?, remind_base=? WHERE id=?",
              (db.now() + 7200, db.now() - 30 * 86400, sketch["id"]))
        n = len(bot.sent)
        await reminders.check_deadlines(app)
        reminder_msgs = [s for s in bot.sent[n:] if "Напоминание" in (s[1].get("text") or "")]
        self.assertEqual(len(reminder_msgs), 1)  # только одно, хотя «прошли» сразу несколько порогов
        await reminders.check_deadlines(app)
        self.assertEqual(len([s for s in bot.sent[n:] if "Напоминание" in (s[1].get("text") or "")]), 1)

        # срок прошёл -> вопрос «сдал?»
        db.ex("UPDATE deadlines SET due_at=? WHERE id=?", (db.now() - 60, sketch["id"]))
        await reminders.check_deadlines(app)
        self.assertIn("Срок наступил", last_text())
        await send(cb(f"dl:done:{sketch['id']}"))
        self.assertEqual(db.deadline(UID, sketch["id"])["status"], "done")

        # отложить
        await send(cb(f"dl:sn:{proj['id']}:60"))
        db.ex("UPDATE deadlines SET snooze_at=? WHERE id=?", (db.now() - 1, proj["id"]))
        await reminders.check_deadlines(app)
        self.assertIn("Отложенное", last_text())

        # сводки
        db.set_user(UID, morning="00:00", last_digest=None)
        await reminders.check_digests(app)

        # мусорные данные кнопок не должны ронять бота
        await send(cb("dl:o:999999"))
        await send(cb("zz:qq"))
        await send(msg("просто текст без даты"))
        await send(cb(f"dl:del:{proj['id']}"))
        await send(cb(f"dl:delok:{proj['id']}"))
        self.assertIsNone(db.deadline(UID, proj["id"]))

        await app.shutdown()
        self.assertEqual(errors, [], f"Ошибки в обработчиках: {errors!r}")


class HomeNavTest(unittest.TestCase):
    """Из шагов «Быстрой настройки» можно вернуться к стартовому сообщению."""

    def test_back_to_start(self):
        global UID
        saved, UID = UID, 222
        try:
            asyncio.run(self._run())
        finally:
            UID = saved

    async def _run(self):
        errors = []

        async def on_error(update, context):
            errors.append(context.error)

        bot = FakeBot(token="123456:TEST")
        app = build_app(bot)
        app.error_handlers.clear()
        app.add_error_handler(on_error)
        await app.initialize()

        async def send(u):
            await app.process_update(Update.de_json(u, bot))

        def last():
            endpoint, data = bot.sent[-1]
            rm = data.get("reply_markup")
            rm = rm.to_dict() if hasattr(rm, "to_dict") else (json.loads(rm) if isinstance(rm, str) else rm or {})
            buttons = [b.get("callback_data") for row in rm.get("inline_keyboard", []) for b in row]
            return endpoint, data.get("text", ""), buttons

        start = msg("/start")
        start["message"]["from"]["first_name"] = "."
        await send(start)
        self.assertTrue(bot.sent[-2][1]["text"].startswith("Сәлем! 👋"))
        ep, text, btns = last()
        self.assertIn("Быстрая настройка", text)
        self.assertIn("sb:preset:h", btns)
        self.assertIn("se:sem:h", btns)

        await send(cb("m:help"))
        ep, text, btns = last()
        self.assertEqual(ep, "editMessageText")
        self.assertEqual(btns, ["m:start"])
        await send(cb("m:start"))
        self.assertIn("Быстрая настройка", last()[1])

        await send(cb("sb:preset:h"))
        ep, text, btns = last()
        self.assertIn("m:start", btns)
        self.assertNotIn("sb:list", btns)
        await send(cb("sb:pt:0"))
        self.assertIn("m:start", last()[2])
        await send(cb("sb:pok"))
        self.assertIn("✅ Предметы выбраны: 1", bot.sent[-2][1]["text"])  # затем «Добавлено предметов»

        await send(cb("se:sem:h"))
        self.assertIn("m:start", last()[2])
        await send(msg("01.09.2026"))
        ep, text, btns = last()
        self.assertIn("Всё готово", text)
        self.assertIn("✅ Начало семестра: 01.09.2026", text)

        # из нижнего меню предметы открываются без кнопки «Назад» к старту
        await send(msg(core.MENU_SUBJECTS))
        self.assertNotIn("m:start", last()[2])
        await send(cb("sb:list:h"))
        self.assertIn("m:start", last()[2])
        # настройки из меню возвращают в настройки, а не к старту
        await send(msg(core.MENU_SETTINGS))
        self.assertIn("m:start", last()[2])  # «🏠 В начало» в настройках
        await send(msg(core.MENU_HOME))      # кнопка нижнего меню
        self.assertEqual(last()[0], "sendMessage")
        self.assertIn("Всё готово", last()[1])
        await send(msg(core.MENU_SETTINGS))
        await send(cb("se:sem"))
        self.assertIn("se:back", last()[2])
        await send(cb("se:sems:2026-09-02"))
        self.assertNotIn("Всё готово", last()[1])

        await app.shutdown()
        self.assertEqual(errors, [], f"Ошибки в обработчиках: {errors!r}")


if __name__ == "__main__":
    unittest.main()

"""Настройки: часовой пояс, семестр, напоминания, сводки, вес экзамена, экспорт."""
import re
from datetime import date
from zoneinfo import ZoneInfo

from telegram import Update

from .. import dates, db, ics
from ..common import B, Ctx, esc, grid, kb, now_local, say, sem_start, set_state, show, user_of
from .home import from_home, home_back, set_from_home, show_home
from ..dates import OFFSET_LABELS, offset_label
from . import backup


def _offsets(user) -> list[int]:
    return sorted({int(x) for x in (user["offsets"] or "").split(",") if x.strip().isdigit()}, reverse=True)


async def show_settings(update: Update, context: Ctx) -> None:
    user = user_of(update)
    ss = sem_start(user)
    now = now_local(user)
    week = dates.week_number(now.date(), ss)
    offs = ", ".join(offset_label(o) for o in _offsets(user)) or "выключены"
    lines = [
        "⚙️ <b>Настройки</b>\n",
        f"🌍 Часовой пояс: <b>{esc(user['tz'])}</b> (сейчас {now:%H:%M})",
        f"🗓 Начало семестра: <b>{dates.fmt_date(ss) if ss else 'не указано'}</b>"
        + (f" → сейчас {week}-я неделя" if week and week > 0 else ""),
        f"🔔 Напоминания: {offs}",
        f"☀️ Утренняя сводка: {'в ' + user['morning'] if user['digest_on'] else 'выкл'}",
        f"📆 Обзор недели (вс, 19:00): {'вкл' if user['weekly_on'] else 'выкл'}",
        f"⚖️ Вес экзамена в итоговой: {user['exam_weight']}%",
    ]
    await show(update, "\n".join(lines), kb(
        [B("🌍 Часовой пояс", "se:tz"), B("🗓 Начало семестра", "se:sem")],
        [B("🔔 Напоминания", "se:off"), B("☀️ Время сводки", "se:morning")],
        [B(("🔕 Выкл" if user["digest_on"] else "🔔 Вкл") + " утр. сводку", "se:dig"),
         B(("🔕 Выкл" if user["weekly_on"] else "🔔 Вкл") + " обзор недели", "se:wk")],
        [B("⚖️ Вес экзамена", "se:ew")],
        [B("📤 Экспорт в календарь", "se:ics"), B("💾 Резервная копия", "se:bk")],
        [B("🏠 В начало", "m:start")],
    ))


async def _offsets_view(update: Update, user) -> None:
    cur = set(_offsets(user))
    btns = [B(("✅ " if o in cur else "⬜ ") + label, f"se:ot:{o}") for o, label in OFFSET_LABELS.items()]
    await show(update, "🔔 <b>Когда напоминать о дедлайне?</b>\n"
                       "Для курсовых проектов советую «за 2 недели» и «за неделю» — "
                       "чтобы успеть с макетом и печатью.\n"
                       "Плюс в момент дедлайна бот спросит, сдал ли ты работу.",
               kb(*grid(btns, 2), [B("« Настройки", "se:back")]))


async def send_ics(update: Update, context: Ctx) -> None:
    user = user_of(update)
    rows = db.active_deadlines(user["id"])
    if not rows:
        await say(update, "Нет активных дедлайнов для экспорта.")
        return
    await update.effective_chat.send_document(
        ics.build(rows, db.now()), filename="deadlines.ics",
        caption=f"📤 Дедлайнов в файле: {len(rows)}. Открой файл на телефоне или импортируй в Google Calendar "
                f"(Настройки → Импорт). При изменениях выгрузи заново.")


async def on_callback(update: Update, context: Ctx, parts: list[str]) -> None:
    user = user_of(update)
    uid = user["id"]
    action = parts[1] if len(parts) > 1 else "back"
    arg = parts[2] if len(parts) > 2 else ""

    if action == "back":
        set_state(context, None)
        await show_settings(update, context)
    elif action == "tz":
        set_state(context, "se_tz")
        await show(update, "🌍 Выбери часовой пояс или напиши свой (например <code>Europe/Moscow</code>):",
                   kb([B("Казахстан — Алматы, Астана (UTC+5)", "se:tzs:Asia/Almaty")],
                      [B("Москва (UTC+3)", "se:tzs:Europe/Moscow"), B("Ташкент (UTC+5)", "se:tzs:Asia/Tashkent")],
                      [B("Бишкек (UTC+6)", "se:tzs:Asia/Bishkek"), B("« Настройки", "se:back")]))
    elif action == "tzs":
        db.set_user(uid, tz=":".join(parts[2:]))
        set_state(context, None)
        await show_settings(update, context)
    elif action == "sem":
        if arg == "h":
            set_from_home(context, True)
        set_state(context, "se_sem")
        today = now_local(user).date()
        quick = []
        if today.month >= 8:
            autumn = date(today.year, 9, 1)
            quick.append([B(f"Осенний: {autumn:%d.%m.%Y}", f"se:sems:{autumn.isoformat()}")])
        await show(update, "🗓 Дата начала семестра (первый день 1-й учебной недели), например <code>01.09.2026</code>.\n"
                           "Нужна, чтобы считать номер недели, числитель/знаменатель и переводить "
                           "«7 неделя» из силлабуса в дату.",
                   kb(*quick, [home_back() if from_home(context) else B("« Настройки", "se:back")]))
    elif action == "sems":
        db.set_user(uid, sem_start=arg)
        set_state(context, None)
        if from_home(context):
            await show_home(update, context)
        else:
            await show_settings(update, context)
    elif action == "off":
        await _offsets_view(update, user)
    elif action == "ot":
        cur = set(_offsets(user))
        cur.symmetric_difference_update({int(arg)})
        db.set_user(uid, offsets=",".join(str(x) for x in sorted(cur, reverse=True)))
        await _offsets_view(update, db.get_user(uid))
    elif action == "morning":
        set_state(context, "se_morning")
        await show(update, "☀️ Во сколько присылать утреннюю сводку? Напиши время, например <code>07:30</code>.",
                   kb([B("07:00", "se:ms:07:00"), B("08:00", "se:ms:08:00"), B("09:00", "se:ms:09:00")],
                      [B("« Настройки", "se:back")]))
    elif action == "ms":
        db.set_user(uid, morning=f"{parts[2]}:{parts[3]}", digest_on=1)
        set_state(context, None)
        await show_settings(update, context)
    elif action == "dig":
        db.set_user(uid, digest_on=0 if user["digest_on"] else 1)
        await show_settings(update, context)
    elif action == "wk":
        db.set_user(uid, weekly_on=0 if user["weekly_on"] else 1)
        await show_settings(update, context)
    elif action == "ew":
        await show(update, "⚖️ Какой вес у итогового экзамена? (обычно 40%: итог = 60% РД + 40% экзамен)",
                   kb([B("30%", "se:ews:30"), B("40%", "se:ews:40"), B("50%", "se:ews:50")],
                      [B("« Настройки", "se:back")]))
    elif action == "ews":
        db.set_user(uid, exam_weight=int(arg))
        await show_settings(update, context)
    elif action == "ics":
        await send_ics(update, context)
    elif action == "bk":
        await backup.send_backup(update, context)


async def on_state_text(update: Update, context: Ctx, st: str, sd: dict, text: str) -> None:
    user = user_of(update)
    uid = user["id"]
    text = text.strip()
    if st == "se_tz":
        try:
            ZoneInfo(text)
        except Exception:
            await say(update, "Не знаю такой часовой пояс. Пример: <code>Asia/Almaty</code>")
            return
        db.set_user(uid, tz=text)
    elif st == "se_sem":
        m = re.match(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})$", text)
        try:
            d = date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else date.fromisoformat(text)
        except (ValueError, AttributeError):
            await say(update, "Формат даты: <code>01.09.2026</code>")
            return
        db.set_user(uid, sem_start=d.isoformat())
        if from_home(context):
            set_state(context, None)
            await show_home(update, context)
            return
    elif st == "se_morning":
        m = re.match(r"([01]?\d|2[0-3])[:.]([0-5]\d)$", text)
        if not m:
            await say(update, "Формат времени: <code>08:00</code>")
            return
        db.set_user(uid, morning=f"{int(m.group(1)):02d}:{m.group(2)}", digest_on=1)
    set_state(context, None)
    await show_settings(update, context)


STATES = {"se_tz", "se_sem", "se_morning"}

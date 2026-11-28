"""Фоновая проверка: напоминания о дедлайнах, «сдал?» после срока, утренняя и недельная сводки.

Всё хранится в базе, поэтому после перезапуска бота ничего не теряется и не дублируется.
"""
import asyncio
import logging
from datetime import datetime, timedelta

from telegram.error import Forbidden, TelegramError
from telegram.ext import Application

from . import dates, db, views
from .common import B, esc, kb, tz_of
from .config import TICK_SECONDS
from .texts import kind_emoji

log = logging.getLogger(__name__)


def _offsets(user) -> list[int]:
    return sorted({int(x) for x in (user["offsets"] or "").split(",") if x.strip().isdigit()}, reverse=True)


def _reminder_kb(d):
    i = d["id"]
    return kb([B("✅ Сдано", f"dl:done:{i}"), B("📂 Открыть", f"dl:o:{i}")],
              [B("💤 1 ч", f"dl:sn:{i}:60"), B("💤 3 ч", f"dl:sn:{i}:180"), B("💤 Завтра утром", f"dl:sn:{i}:tm")])


def _reminder_text(user, d, header: str) -> str:
    now = datetime.now(tz_of(user))
    dt = datetime.fromtimestamp(d["due_at"], tz_of(user))
    lines = [header, "", f"{kind_emoji(d['kind'])} <b>{esc(d['title'])}</b>"]
    if d["subject_name"]:
        lines.append(f"📚 {esc(d['subject_name'])}")
    lines.append(f"📅 {dates.fmt_dt(dt, now)}")
    done, total = views.stages_summary(d["id"])
    if total:
        lines.append(f"🧩 Этапы: {done}/{total} {views.progress_bar(done, total)}")
        if done < total and d["due_at"] - db.now() < 2 * 86400:
            lines.append("⚠️ Не все этапы готовы — расставь приоритеты!")
    if d["notes"]:
        lines.append(f"📝 {esc(d['notes'][:300])}")
    if d["kind"] in ("project", "submit", "review") and 86400 < d["due_at"] - db.now() <= 3 * 86400:
        lines.append("🖨 Совет: печать планшетов перед просмотрами — очереди. Отправь в печать заранее.")
    return "\n".join(lines)


async def _send(app: Application, chat_id: int, text: str, markup=None) -> bool:
    try:
        await app.bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=markup,
                                   disable_web_page_preview=True)
        return True
    except Forbidden:
        log.info("Пользователь %s заблокировал бота", chat_id)
        return True  # повторять смысла нет
    except TelegramError as e:
        log.warning("Не удалось отправить сообщение %s: %s", chat_id, e)
        return False


async def check_deadlines(app: Application) -> None:
    now = db.now()
    users = {u["id"]: u for u in db.q("SELECT * FROM users")}
    rows = db.q(db.DL_SELECT + "WHERE d.status='todo'")
    for d in rows:
        user = users.get(d["user_id"])
        if not user:
            continue
        chat = user["chat_id"]

        # отложенное напоминание
        if d["snooze_at"] and now >= d["snooze_at"]:
            left = d["due_at"] - now
            header = "💤 <b>Отложенное напоминание</b> — " + dates.human_delta(left)
            if await _send(app, chat, _reminder_text(user, d, header), _reminder_kb(d)):
                db.ex("UPDATE deadlines SET snooze_at=NULL WHERE id=?", (d["id"],))
            continue

        # срок наступил
        if now >= d["due_at"]:
            if not d["overdue_sent"]:
                text = _reminder_text(user, d, "⏰ <b>Срок наступил!</b> Успел(а) сдать?")
                markup = kb([B("✅ Да, сдано", f"dl:done:{d['id']}"), B("📅 Перенести", f"dl:mv:{d['id']}")],
                            [B("💤 Напомнить через 3 ч", f"dl:sn:{d['id']}:180")])
                if await _send(app, chat, text, markup):
                    db.ex("UPDATE deadlines SET overdue_sent=1 WHERE id=?", (d["id"],))
            continue

        # обычные напоминания «за N»
        sent = {r["offset_min"] for r in db.q("SELECT offset_min FROM reminders_sent WHERE deadline_id=?",
                                               (d["id"],))}
        base = d["remind_base"] or d["created_at"] or 0
        due_now = [o for o in _offsets(user)
                   if o not in sent and now >= d["due_at"] - o * 60 and d["due_at"] - o * 60 >= base]
        if not due_now:
            continue
        o = min(due_now)  # если бот был выключен — шлём только самое актуальное
        left = d["due_at"] - now
        icon = "🔥" if left < 86400 else ("⏳" if left < 3 * 86400 else "🔔")
        header = f"{icon} <b>Напоминание</b> — {dates.human_delta(left)}"
        if await _send(app, chat, _reminder_text(user, d, header), _reminder_kb(d)):
            for x in due_now:
                db.ex("INSERT OR IGNORE INTO reminders_sent(deadline_id, offset_min) VALUES (?,?)", (d["id"], x))


async def check_digests(app: Application) -> None:
    for user in db.q("SELECT * FROM users"):
        tz = tz_of(user)
        loc = datetime.now(tz)
        today = loc.date().isoformat()
        try:
            hh, mm = (int(x) for x in (user["morning"] or "08:00").split(":"))
        except ValueError:
            hh, mm = 8, 0
        morning = loc.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if user["digest_on"] and user["last_digest"] != today and morning <= loc < morning + timedelta(hours=3):
            if await _send(app, user["chat_id"], views.today_text(user, greeting=True),
                           kb([B("📌 Все дедлайны", "dl:list:a"), B("🗓 Неделя", "m:week")])):
                db.set_user(user["id"], last_digest=today)
        # воскресенье вечером — обзор следующей недели
        if user["weekly_on"] and loc.weekday() == 6 and 19 <= loc.hour < 23 and user["last_weekly"] != today:
            if await _send(app, user["chat_id"],
                           views.week_text(user, "📆 <b>Обзор недели</b> — что впереди"),
                           kb([B("📌 Все дедлайны", "dl:list:a")])):
                db.set_user(user["id"], last_weekly=today)


ZOMBIE_EVERY = 45 * 60
ZOMBIE_TIPS = [
    "💧 Глоток воды? Мозгу на ночной смене она очень нужна.",
    "🧍 Встань на минуту, потянись вверх и покрути плечами.",
    "👀 Правило 20-20-20: посмотри 20 секунд на что-то далеко за окном.",
    "🤲 Разомни запястья: покрути кистями, сожми-разожми кулаки 10 раз.",
    "🪑 Проверь позу: стопы на полу, спина опирается, плечи опущены.",
    "🍎 Перекус? Лучше что-то лёгкое — орехи, фрукт, йогурт.",
    "🌬 Три медленных вдоха: вдох на 4, выдох на 6. Ты молодец, что держишься.",
    "💾 Сохрани файл и сделай бэкап — ночью это особенно обидно терять.",
    "🧠 Ты сделал(а) уже немало. Отметь в приложении закрытые этапы — это тоже прогресс.",
]


async def check_zombie(app: Application) -> None:
    now = db.now()
    for user in db.q("SELECT * FROM users WHERE zombie_until IS NOT NULL AND zombie_until > ?", (now,)):
        last = user["zombie_last"] or 0
        if now - last < ZOMBIE_EVERY:
            continue
        tip = ZOMBIE_TIPS[(now // ZOMBIE_EVERY) % len(ZOMBIE_TIPS)]
        left = (user["zombie_until"] - now) // 60
        text = (f"🧟 <b>Режим зомби</b>\n\n{tip}\n\n"
                f"<i>Без упрёков — просто забота. Осталось ~{left // 60} ч {left % 60} мин.</i>")
        if await _send(app, user["chat_id"], text):
            db.set_user(user["id"], zombie_last=now)
    # режим закончился — пожелать отдыха
    for user in db.q("SELECT * FROM users WHERE zombie_until IS NOT NULL AND zombie_until <= ?", (now,)):
        db.set_user(user["id"], zombie_until=None)
        await _send(app, user["chat_id"], "🌙 Режим зомби выключен. Ты справился(ась). Теперь — сон, "
                                          "даже короткий сон заметно улучшает концентрацию завтра.")


async def loop(app: Application) -> None:
    log.info("Планировщик напоминаний запущен (каждые %s с)", TICK_SECONDS)
    while True:
        try:
            await check_deadlines(app)
            await check_digests(app)
            await check_zombie(app)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Ошибка в планировщике")
        await asyncio.sleep(TICK_SECONDS)

"""Общие помощники для обработчиков."""
import html
import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from . import db
from .config import DEFAULT_TZ
from .texts import (MENU_ADD, MENU_DEADLINES, MENU_GRADES, MENU_HOME, MENU_SCHEDULE, MENU_SETTINGS,
                    MENU_SUBJECTS, MENU_SYLLABUS, MENU_TODAY, MENU_WEEK)

log = logging.getLogger(__name__)
Ctx = ContextTypes.DEFAULT_TYPE

esc = html.escape


def B(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text, callback_data=data)


def kb(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([list(r) for r in rows if r])


def grid(buttons: list[InlineKeyboardButton], cols: int) -> list[list[InlineKeyboardButton]]:
    return [buttons[i:i + cols] for i in range(0, len(buttons), cols)]


MAIN_MENU = ReplyKeyboardMarkup(
    [[MENU_DEADLINES, MENU_ADD, MENU_TODAY],
     [MENU_WEEK, MENU_SCHEDULE, MENU_SUBJECTS],
     [MENU_GRADES, MENU_SYLLABUS, MENU_SETTINGS],
     [MENU_HOME]],
    resize_keyboard=True,
    is_persistent=True,
    input_field_placeholder="Напр.: Эскиз фасада до пт 10:00",
)


def tz_of(user) -> ZoneInfo:
    try:
        return ZoneInfo(user["tz"] or DEFAULT_TZ)
    except Exception:
        return ZoneInfo(DEFAULT_TZ)


def now_local(user) -> datetime:
    return datetime.now(tz_of(user))


def local(user, ts: int) -> datetime:
    return datetime.fromtimestamp(ts, tz_of(user))


def sem_start(user) -> date | None:
    try:
        return date.fromisoformat(user["sem_start"]) if user["sem_start"] else None
    except ValueError:
        return None


def user_of(update: Update):
    u = update.effective_user
    return db.ensure_user(u.id, update.effective_chat.id, u.full_name)


# ---------- состояние диалога ----------

def set_state(context: Ctx, name: str | None, **data) -> None:
    if name is None:
        context.user_data.pop("state", None)
        context.user_data.pop("sd", None)
    else:
        context.user_data["state"] = name
        context.user_data["sd"] = data


def state(context: Ctx) -> tuple[str | None, dict]:
    return context.user_data.get("state"), context.user_data.get("sd", {})


def clip(text: str, limit: int = 4000) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit("\n", 1)[0]
    return cut + "\n…"


async def show(update: Update, text: str, markup=None, edit: bool = True) -> None:
    """Если пришли с инлайн-кнопки — редактируем сообщение, иначе отправляем новое."""
    text = clip(text)
    q = update.callback_query
    if q is not None and edit:
        try:
            await q.edit_message_text(text, reply_markup=markup, parse_mode="HTML",
                                      disable_web_page_preview=True)
            return
        except BadRequest as e:
            if "not modified" in str(e).lower():
                return
            log.debug("edit failed, sending new: %s", e)
    await update.effective_chat.send_message(text, reply_markup=markup, parse_mode="HTML",
                                             disable_web_page_preview=True)


async def say(update: Update, text: str, markup=None) -> None:
    await show(update, text, markup, edit=False)


def short(text: str | None, n: int = 22) -> str:
    if not text:
        return ""
    return text if len(text) <= n else text[: n - 1] + "…"


def progress_bar(done: int, total: int, width: int = 8) -> str:
    if total <= 0:
        return ""
    filled = round(width * done / total)
    return "▓" * filled + "░" * (width - filled)


def guess_subject(user_id: int, text: str) -> int | None:
    """Ищем предмет по словам в названии задачи (напр. «история» -> История архитектуры)."""
    low = text.lower().replace("ё", "е")
    best, best_score = None, 0
    for s in db.subjects(user_id):
        words = [w for w in s["name"].lower().replace("ё", "е").replace("(", " ").split() if len(w) >= 4]
        score = sum(1 for w in words if w[:5] in low)
        if score > best_score:
            best, best_score = s["id"], score
    return best

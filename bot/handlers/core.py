"""Старт, меню, маршрутизация текста и кнопок."""
import logging

from telegram import Update
from telegram.error import BadRequest

from .. import db, views
from ..common import B, MAIN_MENU, Ctx, esc, kb, say, set_state, show, state, user_of
from ..config import ALLOWED_USER_IDS
from ..texts import (HELP, MENU_ADD, MENU_DEADLINES, MENU_GRADES, MENU_HOME, MENU_SCHEDULE, MENU_SETTINGS,
                     MENU_SUBJECTS, MENU_SYLLABUS, MENU_TODAY, MENU_WEEK)
from . import backup, deadlines, grades, schedule, settings, subjects, syllabus
from .home import home_back, set_from_home, show_home

log = logging.getLogger(__name__)


def allowed(update: Update) -> bool:
    return not ALLOWED_USER_IDS or (update.effective_user and update.effective_user.id in ALLOWED_USER_IDS)


async def deny(update: Update) -> None:
    if update.callback_query:
        await update.callback_query.answer("Это личный бот.", show_alert=True)
    elif update.effective_chat:
        await update.effective_chat.send_message("🔒 Это личный бот. Попроси владельца добавить твой ID: "
                                                 f"<code>{update.effective_user.id}</code>", parse_mode="HTML")


# ---------- команды ----------

async def cmd_start(update: Update, context: Ctx) -> None:
    if not allowed(update):
        return await deny(update)
    user_of(update)
    set_state(context, None)
    first = (update.effective_user.first_name or "").strip()
    # имя вроде «.» или из одних эмодзи не подставляем
    hello = f"Сәлем, {esc(first)}! 👋" if any(ch.isalpha() for ch in first) else "Сәлем! 👋"
    await update.effective_chat.send_message(
        f"{hello}\n\nЯ — бот дедлайнов для студента-архитектора КазГАСА. "
        "Слежу за эскизами, клаузурами, просмотрами, подачами и РК, напоминаю заранее, "
        "разбиваю курсовые на этапы, читаю силлабусы и считаю GPA.\n\n"
        "Самый быстрый способ — просто написать: <code>Эскиз фасада до пт 10:00</code>",
        parse_mode="HTML", reply_markup=MAIN_MENU)
    await show_home(update, context, edit=False)


async def cmd_help(update: Update, context: Ctx) -> None:
    if not allowed(update):
        return await deny(update)
    await update.effective_chat.send_message(HELP, parse_mode="HTML", reply_markup=MAIN_MENU)


async def cmd_cancel(update: Update, context: Ctx) -> None:
    set_state(context, None)
    await update.effective_chat.send_message("Отменено.", reply_markup=MAIN_MENU)


async def cmd_add(update: Update, context: Ctx) -> None:
    if not allowed(update):
        return await deny(update)
    set_state(context, None)
    text = " ".join(context.args or []).strip()
    if text:
        await deadlines.quick_add(update, context, text, explicit=True)
    else:
        await deadlines.start_add(update, context)


def simple(fn):
    async def handler(update: Update, context: Ctx) -> None:
        if not allowed(update):
            return await deny(update)
        set_state(context, None)
        set_from_home(context, False)
        await fn(update, context)
    return handler


async def _today(update: Update, context: Ctx) -> None:
    await say(update, views.today_text(user_of(update)), kb([B("🗓 Неделя", "m:week"), B("📌 Все дедлайны", "dl:list:a")]))


async def _week(update: Update, context: Ctx) -> None:
    await say(update, views.week_text(user_of(update)), kb([B("📌 Все дедлайны", "dl:list:a")]))


cmd_today = simple(_today)
cmd_week = simple(_week)
cmd_list = simple(lambda u, c: deadlines.show_list(u, c, "a"))
cmd_subjects = simple(subjects.show_list)
cmd_grades = simple(grades.show_overview)
cmd_schedule = simple(schedule.show_schedule)
cmd_settings = simple(settings.show_settings)
cmd_syllabus = simple(syllabus.show_intro)
cmd_export = simple(settings.send_ics)
cmd_backup = simple(backup.send_backup)
cmd_stats = simple(deadlines.show_stats)


async def cmd_calc(update: Update, context: Ctx) -> None:
    if not allowed(update):
        return await deny(update)
    await grades.calc_command(update, context)


MENU = {
    MENU_DEADLINES: lambda u, c: deadlines.show_list(u, c, "a"),
    MENU_ADD: deadlines.start_add,
    MENU_TODAY: _today,
    MENU_WEEK: _week,
    MENU_SCHEDULE: schedule.show_schedule,
    MENU_SUBJECTS: subjects.show_list,
    MENU_GRADES: grades.show_overview,
    MENU_SYLLABUS: syllabus.show_intro,
    MENU_SETTINGS: settings.show_settings,
    MENU_HOME: lambda u, c: show_home(u, c, edit=False),
}

STATE_HANDLERS = {}
for module in (deadlines, subjects, grades, schedule, settings):
    for name in module.STATES:
        STATE_HANDLERS[name] = module.on_state_text


# ---------- текст ----------

async def on_text(update: Update, context: Ctx) -> None:
    if not allowed(update):
        return await deny(update)
    text = (update.message.text or "").strip()
    if not text:
        return
    if text in MENU:
        set_state(context, None)
        set_from_home(context, False)
        await MENU[text](update, context)
        return
    st, sd = state(context)
    if st in STATE_HANDLERS:
        result = await STATE_HANDLERS[st](update, context, st, sd, text)
        if result is not False:
            return
    elif st:
        set_state(context, None)
    if await deadlines.quick_add(update, context, text):
        return
    await say(update, "Не нашёл в сообщении дату 🤔\n\n"
                      "Чтобы добавить дедлайн, напиши, например:\n<code>Макет до 20.12</code> или "
                      "<code>Клаузура завтра 9:00</code>\nИли пользуйся кнопками меню 👇")


# ---------- кнопки ----------

async def on_callback(update: Update, context: Ctx) -> None:
    query = update.callback_query
    if not allowed(update):
        return await deny(update)
    try:
        await query.answer()
    except BadRequest:
        pass
    parts = (query.data or "").split(":")
    prefix = parts[0]
    if prefix not in ("ad", "sc"):
        # нажатие любой другой кнопки отменяет незавершённый ввод текста (мастера ad/sc многошаговые)
        set_state(context, None)
    try:
        if prefix in ("dl", "ad", "qa", "st"):
            await deadlines.on_callback(update, context, parts)
        elif prefix == "sb":
            await subjects.on_callback(update, context, parts)
        elif prefix == "gr":
            await grades.on_callback(update, context, parts)
        elif prefix == "sc":
            await schedule.on_callback(update, context, parts)
        elif prefix == "se":
            await settings.on_callback(update, context, parts)
        elif prefix == "sy":
            await syllabus.on_callback(update, context, parts)
        elif prefix == "bk":
            await backup.on_callback(update, context, parts)
        elif prefix == "m":
            if parts[1] == "start":
                await show_home(update, context)
            elif parts[1] == "help":
                await show(update, HELP, kb([home_back()]))
            elif parts[1] == "week":
                await _week(update, context)
            elif parts[1] == "today":
                await _today(update, context)
    except (ValueError, IndexError):
        log.warning("bad callback data: %s", query.data)


async def on_document(update: Update, context: Ctx) -> None:
    if not allowed(update):
        return await deny(update)
    set_state(context, None)
    await syllabus.on_document(update, context)


async def on_error(update: object, context: Ctx) -> None:
    log.exception("Ошибка при обработке апдейта", exc_info=context.error)
    if isinstance(update, Update) and update.effective_chat:
        try:
            await update.effective_chat.send_message("😵 Что-то пошло не так. Попробуй ещё раз или /cancel.")
        except Exception:
            pass

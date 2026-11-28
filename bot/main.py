"""Точка входа: python -m bot"""
import asyncio
import logging
import sys

from telegram import BotCommand, MenuButtonWebApp, Update, WebAppInfo
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

from . import cloud_store, db, reminders
from .config import (BOT_TOKEN, KEEPALIVE_MINUTES, KEEPALIVE_URL, WEBAPP_ENABLED, WEBAPP_HOST, WEBAPP_PORT,
                     WEBAPP_URL)
from .handlers import core

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("bot")

COMMANDS = [
    BotCommand("today", "Сегодня: пары, дедлайны, этапы"),
    BotCommand("list", "Все активные дедлайны"),
    BotCommand("add", "Добавить дедлайн"),
    BotCommand("week", "План на 7 дней"),
    BotCommand("subjects", "Предметы"),
    BotCommand("grades", "Оценки и GPA"),
    BotCommand("calc", "Сколько нужно на экзамене: /calc 80 75"),
    BotCommand("schedule", "Расписание пар"),
    BotCommand("syllabus", "Загрузить силлабус"),
    BotCommand("export", "Экспорт в календарь (.ics)"),
    BotCommand("stats", "Статистика"),
    BotCommand("backup", "Резервная копия"),
    BotCommand("settings", "Настройки"),
    BotCommand("help", "Что умеет бот"),
    BotCommand("cancel", "Отменить ввод"),
]


async def keepalive(url: str, minutes: float) -> None:
    """Бесплатные хостинги усыпляют сервис без входящих запросов — периодически открываем свой адрес."""
    import httpx
    log.info("Будильник: %s каждые %s мин.", url, minutes)
    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            await asyncio.sleep(minutes * 60)
            try:
                await client.get(url)
            except httpx.HTTPError as e:
                log.warning("Будильник: %s", e)


async def on_startup(app: Application) -> None:
    result = await cloud_store.restore(app.bot)  # до первого обращения к базе
    if result != "off":
        log.info("Хранилище базы в Telegram: %s", result)
    db.conn()
    await app.bot.set_my_commands(COMMANDS)
    loop = asyncio.get_running_loop()
    app.bot_data["reminder_task"] = loop.create_task(reminders.loop(app))
    app.bot_data["store_task"] = loop.create_task(cloud_store.loop(app.bot))
    if KEEPALIVE_URL:
        app.bot_data["keepalive_task"] = loop.create_task(keepalive(KEEPALIVE_URL, KEEPALIVE_MINUTES))
    if WEBAPP_ENABLED:
        from .webapp.server import serve
        app.bot_data["web_task"] = loop.create_task(serve(app, WEBAPP_HOST, WEBAPP_PORT))
        log.info("Mini App: http://%s:%s", WEBAPP_HOST, WEBAPP_PORT)
    if WEBAPP_URL.startswith("https://"):
        await app.bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="Открыть", web_app=WebAppInfo(url=WEBAPP_URL + "/")))
        log.info("Кнопка меню → %s", WEBAPP_URL)
    elif WEBAPP_URL:
        log.warning("WEBAPP_URL должен начинаться с https:// — Telegram не откроет другой адрес")
    me = await app.bot.get_me()
    log.info("Бот @%s запущен", me.username)


async def on_stop(app: Application) -> None:
    """Перед выключением (перезапуск хостинга, обновление) сохраняем базу в Telegram."""
    try:
        await asyncio.wait_for(cloud_store.save(app.bot), timeout=20)
    except Exception:
        log.exception("Хранилище: не удалось сохранить базу при остановке")


async def on_shutdown(app: Application) -> None:
    for key in ("reminder_task", "web_task", "store_task", "keepalive_task"):
        task = app.bot_data.get(key)
        if task:
            task.cancel()


def build_app(bot=None) -> Application:
    builder = Application.builder()
    builder = builder.bot(bot) if bot is not None else builder.token(BOT_TOKEN)
    app = builder.post_init(on_startup).post_stop(on_stop).post_shutdown(on_shutdown).build()
    app.add_handler(CommandHandler("start", core.cmd_start))
    app.add_handler(CommandHandler("help", core.cmd_help))
    app.add_handler(CommandHandler("cancel", core.cmd_cancel))
    app.add_handler(CommandHandler("add", core.cmd_add))
    app.add_handler(CommandHandler(["list", "deadlines"], core.cmd_list))
    app.add_handler(CommandHandler("today", core.cmd_today))
    app.add_handler(CommandHandler("week", core.cmd_week))
    app.add_handler(CommandHandler("subjects", core.cmd_subjects))
    app.add_handler(CommandHandler(["grades", "gpa"], core.cmd_grades))
    app.add_handler(CommandHandler("calc", core.cmd_calc))
    app.add_handler(CommandHandler("schedule", core.cmd_schedule))
    app.add_handler(CommandHandler("syllabus", core.cmd_syllabus))
    app.add_handler(CommandHandler("settings", core.cmd_settings))
    app.add_handler(CommandHandler(["export", "ics"], core.cmd_export))
    app.add_handler(CommandHandler("backup", core.cmd_backup))
    app.add_handler(CommandHandler("stats", core.cmd_stats))
    app.add_handler(CallbackQueryHandler(core.on_callback))
    app.add_handler(MessageHandler(filters.Document.ALL, core.on_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, core.on_text))
    app.add_error_handler(core.on_error)
    return app


def main() -> None:
    if not BOT_TOKEN:
        print("❌ Не задан BOT_TOKEN. Создай файл .env (см. .env.example) и вставь токен от @BotFather.")
        sys.exit(1)
    build_app().run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=False)


if __name__ == "__main__":
    main()

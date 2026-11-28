"""Хранение базы в Telegram — для бесплатных хостингов, где диск стирается при перезапуске.

Копия data/bot.db лежит файлом в чате CLOUD_BACKUP_CHAT_ID (обычно личный чат владельца с ботом)
и закреплена. При старте, если базы на диске нет, бот скачивает закреплённый файл. Пока работает —
раз в CLOUD_BACKUP_MINUTES минут, если что-то изменилось, заменяет файл в том же сообщении
(без новых сообщений и уведомлений). При остановке сохраняет ещё раз.
"""
import asyncio
import io
import logging
import os
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

from telegram import Bot, InputMediaDocument
from telegram.error import BadRequest, TelegramError

from . import db
from .config import CLOUD_BACKUP_CHAT_ID, CLOUD_BACKUP_MINUTES, DB_PATH

log = logging.getLogger(__name__)

FILE_PREFIX = "kulman-data"
CAPTION = ("💾 Хранилище данных бота: предметы, дедлайны, питомец…\n"
           "Не открепляй и не удаляй это сообщение — бот восстанавливает данные из него после перезапуска.")
SQLITE_MAGIC = b"SQLite format 3\x00"

_state = {"message_id": None, "saved_changes": None, "enabled": False, "restored": False}


def enabled() -> bool:
    return bool(CLOUD_BACKUP_CHAT_ID) and DB_PATH != ":memory:"


def _is_ours(message) -> bool:
    doc = getattr(message, "document", None)
    return bool(doc and (doc.file_name or "").startswith(FILE_PREFIX))


async def restore(bot: Bot) -> str:
    """Вызывать до первого обращения к базе. Возвращает, что произошло (для лога и тестов)."""
    if not enabled():
        return "off"
    try:
        chat = await bot.get_chat(CLOUD_BACKUP_CHAT_ID)
    except TelegramError as e:
        # Без доступа к чату автосохранение не включаем: иначе можно закрепить пустую базу.
        log.error("Хранилище: нет доступа к чату %s (%s). Напиши боту /start и перезапусти.", CLOUD_BACKUP_CHAT_ID, e)
        return "no-chat"
    _state["enabled"] = True
    pinned = chat.pinned_message
    if pinned is not None and _is_ours(pinned):
        _state["message_id"] = pinned.message_id
    path = Path(DB_PATH)
    if path.exists() and path.stat().st_size > 0:
        return "local"  # база уже есть на диске (обычный перезапуск на своём компьютере)
    if _state["message_id"] is None:
        log.warning("Хранилище: закреплённой копии нет — начинаю с пустой базы.")
        return "empty"
    tg_file = await bot.get_file(pinned.document.file_id)
    data = bytes(await tg_file.download_as_bytearray())
    if not data.startswith(SQLITE_MAGIC):
        log.error("Хранилище: закреплённый файл — не база SQLite, пропускаю.")
        _state["message_id"] = None
        return "bad-file"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".restore")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    _state["restored"] = True
    log.info("Хранилище: база восстановлена из Telegram (%d КБ).", len(data) // 1024)
    return "restored"


def _snapshot() -> bytes:
    """Согласованная копия базы (с учётом WAL) в памяти."""
    src = db.conn()
    with tempfile.TemporaryDirectory() as tmp:
        dst_path = os.path.join(tmp, "copy.db")
        dst = sqlite3.connect(dst_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
        return Path(dst_path).read_bytes()


async def save(bot: Bot, force: bool = False) -> bool:
    """Загружает копию, если база изменилась. Возвращает True, если файл отправлен."""
    if not (enabled() and _state["enabled"]):
        return False
    changes = db.conn().total_changes
    if not force and changes == _state["saved_changes"]:
        return False
    data = _snapshot()
    name = f"{FILE_PREFIX}-{datetime.now():%Y%m%d-%H%M}.db"
    media = io.BytesIO(data)
    msg_id = _state["message_id"]
    if msg_id is not None:
        try:
            await bot.edit_message_media(
                chat_id=CLOUD_BACKUP_CHAT_ID, message_id=msg_id,
                media=InputMediaDocument(media, filename=name, caption=CAPTION))
            _state["saved_changes"] = changes
            return True
        except BadRequest as e:
            if "not modified" in str(e).lower():
                _state["saved_changes"] = changes
                return False
            log.warning("Хранилище: не удалось обновить сообщение (%s) — отправляю новое.", e)
            media = io.BytesIO(data)
    msg = await bot.send_document(CLOUD_BACKUP_CHAT_ID, media, filename=name, caption=CAPTION,
                                  disable_notification=True)
    _state["message_id"] = msg.message_id
    try:
        await bot.pin_chat_message(CLOUD_BACKUP_CHAT_ID, msg.message_id, disable_notification=True)
    except TelegramError as e:
        log.warning("Хранилище: не удалось закрепить сообщение: %s", e)
    _state["saved_changes"] = changes
    return True


async def loop(bot: Bot) -> None:
    if not (enabled() and _state["enabled"]):
        return
    log.info("Хранилище: автосохранение базы в Telegram каждые %s мин.", CLOUD_BACKUP_MINUTES)
    if _state["restored"]:
        _state["saved_changes"] = db.conn().total_changes  # только что скачали — заново не загружаем
    else:
        await save(bot, force=True)
    while True:
        await asyncio.sleep(CLOUD_BACKUP_MINUTES * 60)
        try:
            await save(bot)
        except Exception:
            log.exception("Хранилище: ошибка сохранения")

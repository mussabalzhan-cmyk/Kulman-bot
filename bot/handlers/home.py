"""Стартовое сообщение «Быстрая настройка» — к нему можно вернуться из любого шага (кнопка m:start или /start)."""
from telegram import InlineKeyboardButton, Update, WebAppInfo

from .. import db
from ..common import B, Ctx, kb, sem_start, show, user_of
from ..config import WEBAPP_URL

BACK = "« Назад"


def home_back() -> InlineKeyboardButton:
    return B(BACK, "m:start")


# Пока пользователь идёт по шагам из стартового сообщения, экраны предметов и семестра показывают
# «« Назад» к нему, а после выбора возвращают туда же. Кнопки нижнего меню и команды сбрасывают флаг.
def set_from_home(context: Ctx, on: bool) -> None:
    if on:
        context.user_data["from_home"] = True
    else:
        context.user_data.pop("from_home", None)


def from_home(context: Ctx) -> bool:
    return bool(context.user_data.get("from_home"))


def home_view(user) -> tuple[str, object]:
    subjects = db.subjects(user["id"])
    ss = sem_start(user)
    rows = []
    if WEBAPP_URL.startswith("https://"):
        rows.append([InlineKeyboardButton("📱 Открыть приложение", web_app=WebAppInfo(url=WEBAPP_URL + "/"))])
    if subjects:
        step1 = f"✅ Предметы выбраны: {len(subjects)}"
        rows.append([B("📚 Мои предметы", "sb:list:h"), B("📋 Типовые предметы", "sb:preset:h")])
    else:
        step1 = "1. Отметь предметы семестра"
        rows.append([B("📋 Выбрать мои предметы", "sb:preset:h")])
    if ss:
        step2 = f"✅ Начало семестра: {ss:%d.%m.%Y}"
        rows.append([B("🗓 Изменить начало семестра", "se:sem:h")])
    else:
        step2 = "2. Укажи дату начала семестра"
        rows.append([B("🗓 Указать начало семестра", "se:sem:h")])
    step3 = "3. Пришли силлабусы файлами — я сам найду сроки 📄"
    title = "<b>Всё готово</b> 🎉" if subjects and ss else "<b>Быстрая настройка</b> (1 минута):"
    rows.append([B("❓ Что умеет бот", "m:help")])
    return f"{title}\n{step1}\n{step2}\n{step3}", kb(*rows)


async def show_home(update: Update, context: Ctx, edit: bool = True) -> None:
    set_from_home(context, False)
    text, markup = home_view(user_of(update))
    await show(update, text, markup, edit=edit)

"""Загрузка силлабуса: файл прикрепляется к предмету, из текста извлекаются контрольные точки."""
from datetime import datetime

from telegram import Update

from .. import dates, db, syllabus
from ..common import B, Ctx, esc, grid, kb, now_local, say, sem_start, short, show, user_of
from ..texts import kind_emoji
from . import backup

SUPPORTED = (".pdf", ".docx", ".txt", ".md")
MAX_SIZE = 20 * 1024 * 1024  # лимит Bot API на скачивание


async def show_intro(update: Update, context: Ctx) -> None:
    user = user_of(update)
    subs = db.subjects(user["id"])
    with_syl = [s for s in subs if s["syllabus_file_id"]]
    lines = ["📄 <b>Силлабус</b>\n",
             "Пришли файл силлабуса (<b>PDF</b>, <b>DOCX</b> или TXT) прямо в чат. Я:",
             "1) прикреплю его к предмету — всегда под рукой;",
             "2) найду в нём контрольные точки: РК1/РК2, просмотры, подачи, клаузуры, СРО, экзамен;",
             "3) предложу добавить их как дедлайны (даты или учебные недели).",
             ""]
    if not sem_start(user):
        lines.append("⚠️ Укажи <b>начало семестра</b> в ⚙️ Настройках — тогда «7 неделя» превратится в дату.")
    if with_syl:
        lines.append("\n<b>Загруженные силлабусы:</b>")
    btns = [B(f"📄 {short(s['name'], 28)}", f"sb:syl:{s['id']}") for s in with_syl]
    await show(update, "\n".join(lines), kb(*grid(btns, 2)) if btns else None)


async def on_document(update: Update, context: Ctx) -> None:
    user = user_of(update)
    doc = update.message.document
    name = doc.file_name or "file"
    low = name.lower()

    if low.endswith(".json"):
        await backup.on_backup_file(update, context)
        return
    if low.endswith(".doc"):
        await say(update, "Старый формат .doc не читаю 😔 Открой файл в Word и сохрани как <b>.docx</b> или PDF.")
        return
    if not low.endswith(SUPPORTED):
        await say(update, "Пришли силлабус в формате PDF, DOCX или TXT.")
        return
    if doc.file_size and doc.file_size > MAX_SIZE:
        await say(update, "Файл больше 20 МБ — Telegram не даёт ботам скачивать такие. Сожми PDF.")
        return

    context.user_data["syl_file"] = {"file_id": doc.file_id, "name": name}
    preset = context.user_data.pop("syl_subject", None)
    if preset and db.subject(user["id"], preset):
        await _process(update, context, preset)
        return
    subs = db.subjects(user["id"])
    btns = [B(short(s["name"], 30), f"sy:s:{s['id']}") for s in subs]
    await say(update, f"📄 <b>{esc(name)}</b>\nК какому предмету относится силлабус?",
              kb(*grid(btns, 2), [B("➕ Новый предмет (из имени файла)", "sy:s:new")],
                 [B("Без предмета — только найти сроки", "sy:s:0")]))


async def _process(update: Update, context: Ctx, sid: int | None) -> None:
    user = user_of(update)
    info = context.user_data.get("syl_file")
    if not info:
        await show(update, "Пришли файл силлабуса ещё раз.")
        return
    await show(update, "⏳ Читаю силлабус…")
    try:
        tg_file = await context.bot.get_file(info["file_id"])
        data = bytes(await tg_file.download_as_bytearray())
    except Exception:
        await say(update, "Не получилось скачать файл, попробуй ещё раз.")
        return
    if sid:
        db.update_subject(user["id"], sid, syllabus_file_id=info["file_id"], syllabus_name=info["name"])
    text = syllabus.extract_text(data, info["name"])
    if sid and text.strip():
        db.update_subject(user["id"], sid, syllabus_text=text[:200000])
    if not text.strip():
        await say(update, ("📎 Файл прикреплён к предмету.\n" if sid else "")
                  + "Не удалось достать текст — похоже, это скан (картинка). "
                    "Сроки добавь вручную через «➕ Добавить».")
        return
    now = now_local(user)
    cands = syllabus.find_candidates(text, now, sem_start(user))
    context.user_data["syl_cands"] = {"sid": sid, "items": [
        {"title": c.title, "kind": c.kind, "due": int(c.due.timestamp()) if c.due else None,
         "week": c.week, "guessed": c.guessed, "sel": c.selected} for c in cands]}
    if not cands:
        await say(update, ("📎 Силлабус прикреплён к предмету.\n" if sid else "")
                  + "Контрольных точек со сроками не нашёл. Добавь их вручную — например:\n"
                    "<code>РК1 7 неделя</code>, <code>Просмотр эскизов 14.10</code>")
        return
    await _show_cands(update, context, edit=False)


async def _show_cands(update: Update, context: Ctx, edit: bool = True) -> None:
    user = user_of(update)
    data = context.user_data.get("syl_cands")
    if not data:
        return
    now = now_local(user)
    s = db.subject(user["id"], data["sid"]) if data["sid"] else None
    lines = [f"🔎 <b>Нашёл в силлабусе</b>{(' · ' + esc(s['name'])) if s else ''}\n"]
    btns = []
    no_date = False
    for i, c in enumerate(data["items"], 1):
        mark = "✅" if c["sel"] else "⬜"
        if c["due"]:
            when = dates.fmt_dt(datetime.fromtimestamp(c["due"], now.tzinfo), now)
            if c["week"]:
                when += f" ({c['week']} нед.)"
            if c["due"] < db.now():
                when += " — <i>уже прошло</i>"
        else:
            no_date = True
            when = f"{c['week']}-я неделя — нет даты" if c["week"] else "без даты"
        guess = " <i>(типично)</i>" if c["guessed"] else ""
        lines.append(f"{mark} {i}. {kind_emoji(c['kind'])} {esc(c['title'])} — {when}{guess}")
        btns.append(B(f"{mark}{i}", f"sy:t:{i - 1}"))
    if no_date:
        lines.append("\n⚠️ Для пунктов без даты укажи начало семестра (⚙️ Настройки) и загрузи файл снова.")
    lines.append("\nОтметь нужное и нажми «Добавить». Прошедшие пункты не отмечены — добавь их, "
                 "если хочешь видеть в статистике. Названия и сроки потом можно поправить.")
    n_sel = sum(1 for c in data["items"] if c["sel"] and c["due"])
    await show(update, "\n".join(lines),
               kb(*grid(btns, 6), [B("☑️ Все", "sy:all"), B("⬜ Никаких", "sy:none")],
                  [B(f"➕ Добавить ({n_sel})", "sy:ok"), B("✖️ Отмена", "sy:x")]), edit=edit)


async def on_callback(update: Update, context: Ctx, parts: list[str]) -> None:
    user = user_of(update)
    action = parts[1] if len(parts) > 1 else ""
    arg = parts[2] if len(parts) > 2 else ""
    if action == "s":
        if arg == "new":
            info = context.user_data.get("syl_file") or {}
            name = (info.get("name") or "Предмет").rsplit(".", 1)[0].replace("_", " ").strip()
            name = name.removeprefix("Силлабус").removeprefix("силлабус").strip(" -_") or "Новый предмет"
            sid = db.add_subject(user["id"], name[:80])
            await say(update, f"Создал предмет «{esc(name[:80])}». Название можно поправить в 📚 Предметах.")
        else:
            sid = int(arg) or None
        await _process(update, context, sid)
        return
    data = context.user_data.get("syl_cands")
    if not data:
        await show(update, "Список устарел — пришли силлабус заново.")
        return
    if action == "t":
        i = int(arg)
        if 0 <= i < len(data["items"]):
            item = data["items"][i]
            item["sel"] = not item["sel"] if item["due"] else False
        await _show_cands(update, context)
    elif action in ("all", "none"):
        for c in data["items"]:
            c["sel"] = bool(c["due"]) and action == "all"
        await _show_cands(update, context)
    elif action == "x":
        context.user_data.pop("syl_cands", None)
        await show(update, "Ок, ничего не добавляю. Файл силлабуса сохранён у предмета.")
    elif action == "ok":
        added = 0
        existing = {(d["title"].lower(), d["due_at"]) for d in db.active_deadlines(user["id"])}
        for c in data["items"]:
            if c["sel"] and c["due"] and (c["title"].lower(), c["due"]) not in existing:
                db.add_deadline(user["id"], c["title"], c["due"], c["kind"], data["sid"],
                                priority=3 if c["kind"] in ("rk", "exam", "review") else 2)
                added += 1
        context.user_data.pop("syl_cands", None)
        await show(update, f"✅ Добавлено дедлайнов: <b>{added}</b>.\nНапоминания включены.",
                   kb([B("📌 Открыть дедлайны", "dl:list:a")]))


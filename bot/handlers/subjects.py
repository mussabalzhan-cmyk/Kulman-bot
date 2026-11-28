"""Предметы (дисциплины): список, карточка, типовой набор, редактирование, оценки."""
from telegram import Update

from .. import db, grading, views
from ..common import B, Ctx, esc, grid, kb, say, set_state, short, show, user_of
from ..texts import PRESET_SUBJECTS
from .home import from_home, home_back, set_from_home, show_home


async def show_list(update: Update, context: Ctx) -> None:
    user = user_of(update)
    subs = db.subjects(user["id"])
    if not subs:
        await show(update,
                   "📚 <b>Предметы</b>\n\nПока пусто. Можно отметить типовые дисциплины направления "
                   "«Архитектура» или добавить свои.",
                   kb([B("📋 Выбрать из типовых", "sb:preset")], [B("➕ Свой предмет", "sb:add")],
                      [home_back()] if from_home(context) else None))
        return
    total_cr = sum(s["credits"] or 0 for s in subs)
    lines = [f"📚 <b>Предметы</b> · {len(subs)} шт., {total_cr} кредитов\n"]
    btns = []
    for s in subs:
        n = len(db.active_deadlines(user["id"], s["id"]))
        syl = " 📄" if s["syllabus_file_id"] else ""
        lines.append(f"• <b>{esc(s['name'])}</b> — {s['credits']} кр., дедлайнов: {n}{syl}"
                     + (f"\n   👤 {esc(s['teacher'])}" if s["teacher"] else ""))
        btns.append(B(short(s["name"], 30), f"sb:o:{s['id']}"))
    await show(update, "\n".join(lines),
               kb(*grid(btns, 2), [B("➕ Добавить", "sb:add"), B("📋 Типовые", "sb:preset")],
                  [home_back()] if from_home(context) else None))


async def open_card(update: Update, context: Ctx, sid: int, prefix: str = "", edit: bool = True) -> None:
    user = user_of(update)
    s = db.subject(user["id"], sid)
    if not s:
        await show(update, "Предмет не найден.", kb([B("« Предметы", "sb:list")]))
        return
    active = db.active_deadlines(user["id"], sid)
    lines = [f"📚 <b>{esc(s['name'])}</b>",
             f"🎓 Кредитов: {s['credits']}",
             f"👤 Преподаватель: {esc(s['teacher']) if s['teacher'] else '—'}"]
    rd = grading.admission(s["rk1"], s["rk2"])
    fin = grading.final_score(s["rk1"], s["rk2"], s["exam"], user["exam_weight"] or 40)
    if fin is not None:
        let, gp, _ = grading.letter(fin)
        lines.append(f"📊 Итог: {grading.round_half_up(fin)} ({let}, {gp:.2f})")
    elif rd is not None:
        lines.append(f"📊 Рейтинг допуска: {rd:g}")
    lines.append(f"📄 Силлабус: {esc(s['syllabus_name']) if s['syllabus_file_id'] else 'не загружен'}")
    if s["notes"]:
        lines.append(f"📝 {esc(s['notes'])}")
    if active:
        lines.append(f"\n<b>Дедлайны ({len(active)})</b>")
        now_ts = db.now()
        lines += [views.deadline_line(user, d, now_ts, with_subject=False) for d in active[:8]]
    rows = [
        [B("➕ Дедлайн", f"ad:sub:{sid}"), B("📌 Все дедлайны", f"dl:list:s{sid}")],
        [B("📊 Оценки", f"gr:e:{sid}"), B("📄 Силлабус", f"sb:syl:{sid}")],
        [B("✏️ Название", f"sb:ed:{sid}:name"), B("👤 Преподаватель", f"sb:ed:{sid}:teacher")],
        [B("🎓 Кредиты", f"sb:cr:{sid}"), B("📝 Заметка", f"sb:ed:{sid}:notes")],
        [B("🗑 Удалить", f"sb:del:{sid}"), B("« Предметы", "sb:list")],
    ]
    await show(update, prefix + "\n".join(lines), kb(*rows), edit=edit)


def _preset_kb(selected: set[int], home: bool = False):
    btns = [B(("✅ " if i in selected else "⬜ ") + short(name, 30), f"sb:pt:{i}")
            for i, (name, _cr) in enumerate(PRESET_SUBJECTS)]
    return kb(*grid(btns, 2),
              [B(f"➕ Добавить выбранные ({len(selected)})", "sb:pok")],
              [home_back() if home else B("« Предметы", "sb:list")])


async def on_callback(update: Update, context: Ctx, parts: list[str]) -> None:
    user = user_of(update)
    uid = user["id"]
    action = parts[1] if len(parts) > 1 else "list"
    arg = parts[2] if len(parts) > 2 else ""

    if action in ("list", "preset") and arg == "h":
        set_from_home(context, True)
    if action == "list":
        await show_list(update, context)
    elif action == "o":
        await open_card(update, context, int(arg))
    elif action == "add":
        set_state(context, "sb_name")
        await say(update, "Напиши название предмета. Можно сразу с кредитами и преподавателем:\n"
                          "<code>Архитектурное проектирование; 8; Иванов А.А.</code>")
    elif action == "preset":
        existing = {s["name"].lower() for s in db.subjects(uid)}
        sel = context.user_data.setdefault("preset_sel", set())
        sel.clear()
        context.user_data["preset_existing"] = existing
        await show(update, "📋 Отметь свои дисциплины этого семестра (кредиты потом можно поправить):",
                   _preset_kb(sel, from_home(context)))
    elif action == "pt":
        sel = context.user_data.setdefault("preset_sel", set())
        i = int(arg)
        sel.symmetric_difference_update({i})
        await show(update, "📋 Отметь свои дисциплины этого семестра (кредиты потом можно поправить):",
                   _preset_kb(sel, from_home(context)))
    elif action == "pok":
        sel = context.user_data.pop("preset_sel", set())
        existing = {s["name"].lower() for s in db.subjects(uid)}
        added = 0
        for i in sorted(sel):
            name, cr = PRESET_SUBJECTS[i]
            if name.lower() not in existing:
                db.add_subject(uid, name, cr)
                added += 1
        if from_home(context):
            await show_home(update, context)
        else:
            await show_list(update, context)
        if added:
            await say(update, f"Добавлено предметов: {added}.\nСовет: загрузи силлабусы (📄 Силлабус) — "
                              f"бот сам вытащит из них РК, просмотры и подачи.")
    elif action == "cr":
        sid = int(arg)
        btns = [B(str(n), f"sb:scr:{sid}:{n}") for n in (2, 3, 4, 5, 6, 7, 8, 10, 12)]
        await show(update, "Сколько кредитов (ECTS) у предмета?",
                   kb(*grid(btns, 5), [B("« Назад", f"sb:o:{sid}")]))
    elif action == "scr":
        sid = int(arg)
        db.update_subject(uid, sid, credits=int(parts[3]))
        await open_card(update, context, sid)
    elif action == "ed":
        sid, field = int(arg), parts[3]
        set_state(context, "sb_edit", sid=sid, field=field)
        prompt = {"name": "Новое название:", "teacher": "ФИО преподавателя (или <code>-</code> чтобы очистить):",
                  "notes": "Заметка о предмете (кабинет кафедры, контакты, требования). <code>-</code> — очистить:"}
        await say(update, prompt.get(field, "Введите значение:"))
    elif action == "syl":
        sid = int(arg)
        s = db.subject(uid, sid)
        if s and s["syllabus_file_id"]:
            await update.effective_chat.send_document(s["syllabus_file_id"], caption=f"📄 {s['name']}")
        else:
            context.user_data["syl_subject"] = sid
            await say(update, "Силлабус ещё не загружен. Пришли файл (PDF, DOCX или TXT) — "
                              "я прикреплю его к этому предмету и найду в нём сроки.")
    elif action == "del":
        sid = int(arg)
        s = db.subject(uid, sid)
        if s:
            await show(update, f"Удалить предмет «<b>{esc(s['name'])}</b>»?\n"
                               f"Дедлайны останутся (без предмета), пары из расписания удалятся.",
                       kb([B("🗑 Да", f"sb:delok:{sid}"), B("Отмена", f"sb:o:{sid}")]))
    elif action == "delok":
        db.delete_subject(uid, int(arg))
        await show_list(update, context)


async def on_state_text(update: Update, context: Ctx, st: str, sd: dict, text: str) -> None:
    user = user_of(update)
    uid = user["id"]
    if st == "sb_name":
        parts = [p.strip() for p in text.split(";")]
        name = parts[0]
        credits = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 5
        teacher = parts[2] if len(parts) > 2 and parts[2] else None
        sid = db.add_subject(uid, name, credits, teacher)
        set_state(context, None)
        await open_card(update, context, sid, prefix="✅ Предмет добавлен\n\n", edit=False)
    elif st == "sb_edit":
        value = None if text.strip() == "-" else text.strip()[:500]
        if sd["field"] == "name" and not value:
            await say(update, "Название не может быть пустым.")
            return
        db.update_subject(uid, sd["sid"], **{sd["field"]: value})
        set_state(context, None)
        await open_card(update, context, sd["sid"], edit=False)


STATES = {"sb_name", "sb_edit"}

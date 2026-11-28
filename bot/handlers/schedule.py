"""Расписание пар: по дням недели, числитель / знаменатель."""
import re

from telegram import Update

from .. import dates, db, views
from ..common import B, Ctx, esc, grid, kb, now_local, say, set_state, short, show, user_of

RE_RANGE = re.compile(r"(\d{1,2})[:.](\d{2})\s*(?:[-–—]\s*(\d{1,2})[:.](\d{2}))?\s*(.*)")
PARITY = {0: "каждую неделю", 1: "числитель (нечётные)", 2: "знаменатель (чётные)"}


async def show_schedule(update: Update, context: Ctx) -> None:
    user = user_of(update)
    rows = db.classes(user["id"])
    now = now_local(user)
    head = views.week_header(user, now.date())
    lines = ["🕑 <b>Расписание</b>" + (f"\n<i>Сейчас: {head}</i>" if head else
                                        "\n<i>Укажи начало семестра в ⚙️ Настройках, чтобы видеть номер недели "
                                        "и числитель/знаменатель.</i>")]
    if not rows:
        lines.append("\nПар пока нет. Добавь их — и в утренней сводке будет расписание на день.")
    for wd in range(7):
        day = [c for c in rows if c["weekday"] == wd]
        if not day:
            continue
        lines.append(f"\n<b>{dates.WD_FULL[wd]}</b>")
        lines += [views.class_line(c) for c in day]
    btn = [[B("➕ Добавить пару", "sc:add")]]
    if rows:
        btn[0].append(B("🗑 Удалить пару", "sc:rml"))
    await show(update, "\n".join(lines), kb(*btn))


async def on_callback(update: Update, context: Ctx, parts: list[str]) -> None:
    user = user_of(update)
    uid = user["id"]
    action = parts[1] if len(parts) > 1 else "list"
    arg = parts[2] if len(parts) > 2 else ""

    if action == "list":
        await show_schedule(update, context)
    elif action == "add":
        subs = db.subjects(uid)
        if not subs:
            await show(update, "Сначала добавь предметы.", kb([B("📚 Предметы", "sb:list")]))
            return
        btns = [B(short(s["name"], 30), f"sc:s:{s['id']}") for s in subs]
        await show(update, "Какой предмет?", kb(*grid(btns, 2), [B("« Расписание", "sc:list")]))
    elif action == "s":
        set_state(context, "sc_pick", sid=int(arg))
        btns = [B(dates.WD_SHORT[i].upper(), f"sc:d:{i}") for i in range(6)] + [B("ВС", "sc:d:6")]
        await show(update, "В какой день?", kb(btns, [B("« Расписание", "sc:list")]))
    elif action == "d":
        set_state(context, "sc_time", sid=context.user_data.get("sd", {}).get("sid"), wd=int(arg))
        await show(update, f"<b>{dates.WD_FULL[int(arg)]}</b>. Время и аудитория:\n"
                           "<code>09:00-10:50 305</code> или <code>13:00 мастерская 2</code>")
    elif action == "p":
        sd = context.user_data.get("sd", {})
        if "start" not in sd:
            await show_schedule(update, context)
            return
        db.ex("INSERT INTO classes(user_id, subject_id, weekday, start_t, end_t, room, parity) VALUES (?,?,?,?,?,?,?)",
              (uid, sd["sid"], sd["wd"], sd["start"], sd.get("end"), sd.get("room"), int(arg)))
        set_state(context, None)
        await show_schedule(update, context)
    elif action == "rml":
        rows = db.classes(uid)
        btns = [B(f"{dates.WD_SHORT[c['weekday']]} {c['start_t']} {short(c['subject_name'] or '', 18)}",
                  f"sc:rm:{c['id']}") for c in rows]
        await show(update, "Какую пару удалить?", kb(*grid(btns, 2), [B("« Расписание", "sc:list")]))
    elif action == "rm":
        db.ex("DELETE FROM classes WHERE id=? AND user_id=?", (int(arg), uid))
        await show_schedule(update, context)


async def on_state_text(update: Update, context: Ctx, st: str, sd: dict, text: str) -> None:
    m = RE_RANGE.match(text.strip())
    if not m or int(m.group(1)) > 23:
        await say(update, "Не понял время. Пример: <code>09:00-10:50 305</code>")
        return
    start = f"{int(m.group(1)):02d}:{m.group(2)}"
    end = f"{int(m.group(3)):02d}:{m.group(4)}" if m.group(3) else None
    room = m.group(5).strip().removeprefix("ауд.").removeprefix("ауд").strip() or None
    set_state(context, "sc_parity", sid=sd["sid"], wd=sd["wd"], start=start, end=end, room=room)
    await say(update, f"{start}{'–' + end if end else ''}{' · ауд. ' + esc(room) if room else ''}\nКак часто?",
              kb([B("Каждую неделю", "sc:p:0")], [B("Числитель", "sc:p:1"), B("Знаменатель", "sc:p:2")]))


STATES = {"sc_time"}

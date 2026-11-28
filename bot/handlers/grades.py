"""Оценки: РК1, РК2, экзамен, итог, GPA и калькулятор «сколько нужно на экзамене»."""
from telegram import Update

from .. import db, grading, views
from ..common import B, Ctx, esc, grid, kb, say, set_state, short, show, user_of


async def show_overview(update: Update, context: Ctx) -> None:
    user = user_of(update)
    subs = db.subjects(user["id"])
    btns = [B(short(s["name"], 30), f"gr:e:{s['id']}") for s in subs]
    rows = grid(btns, 2)
    if not subs:
        rows.append([B("📚 Добавить предметы", "sb:list")])
    await show(update, views.grades_overview(user), kb(*rows))


async def open_subject(update: Update, context: Ctx, sid: int, edit: bool = True) -> None:
    user = user_of(update)
    s = db.subject(user["id"], sid)
    if not s:
        return
    set_state(context, "gr_input", sid=sid)
    await show(update, views.subject_grades_text(user, s),
               kb([B("« Все оценки", "gr:list"), B("📚 Предмет", f"sb:o:{sid}")]), edit=edit)


def _parse_scores(text: str) -> list[float | None] | None:
    vals: list[float | None] = []
    for tok in text.replace(",", ".").replace(";", " ").split():
        if tok in ("-", "—", "–", "нет"):
            vals.append(None)
            continue
        try:
            v = float(tok)
        except ValueError:
            return None
        if not 0 <= v <= 100:
            return None
        vals.append(v)
    return vals if 1 <= len(vals) <= 3 else None


async def on_callback(update: Update, context: Ctx, parts: list[str]) -> None:
    action = parts[1] if len(parts) > 1 else "list"
    if action == "list":
        set_state(context, None)
        await show_overview(update, context)
    elif action == "e":
        await open_subject(update, context, int(parts[2]))


async def on_state_text(update: Update, context: Ctx, st: str, sd: dict, text: str) -> bool | None:
    user = user_of(update)
    vals = _parse_scores(text)
    if vals is None and any(ch.isalpha() for ch in text.replace("нет", "")):
        # пользователь написал что-то другое — выходим из режима ввода баллов
        set_state(context, None)
        return False
    if vals is None:
        await say(update, "Нужно 1–3 числа от 0 до 100 через пробел: <code>РК1 РК2 Экзамен</code>, "
                          "например <code>85 90</code>. Прочерк <code>-</code> — нет оценки.")
        return
    s = db.subject(user["id"], sd["sid"])
    if not s:
        set_state(context, None)
        return
    fields = {}
    for key, v in zip(("rk1", "rk2", "exam"), vals):
        fields[key] = v
    db.update_subject(user["id"], sd["sid"], **fields)
    await open_subject(update, context, sd["sid"], edit=False)


async def calc_command(update: Update, context: Ctx) -> None:
    user = user_of(update)
    w = user["exam_weight"] or 40
    args = context.args or []
    vals = _parse_scores(" ".join(args)) if args else None
    if not vals or len(vals) < 2 or vals[0] is None or vals[1] is None:
        await say(update, "Калькулятор: <code>/calc РК1 РК2</code> или <code>/calc РК1 РК2 Экзамен</code>\n"
                          "Например: <code>/calc 80 75</code>")
        return
    rd = grading.admission(vals[0], vals[1])
    lines = [f"🧮 РК1 {vals[0]:g} · РК2 {vals[1]:g} → РД <b>{rd:g}</b>"
             + (" ✅ допуск" if rd >= 50 else " ❌ нет допуска (нужно ≥ 50)")]
    if len(vals) == 3 and vals[2] is not None:
        fin = grading.final_score(vals[0], vals[1], vals[2], w)
        let, gp, trad = grading.letter(fin)
        lines.append(f"Экзамен {vals[2]:g} → итог <b>{grading.round_half_up(fin)}</b> = <b>{let}</b> "
                     f"(GPA {gp:.2f}, {trad})")
    elif rd >= 50:
        lines.append(f"\n🎯 Нужно на экзамене (вес {w}%):")
        for let, minimum, need in grading.needed_table(rd, w):
            lines.append(f"  {let} ({minimum}+): " + ("недостижимо" if need is None else f"≥ <b>{need}</b>"))
            if need == 50:
                break
    await say(update, "\n".join(lines))


STATES = {"gr_input"}

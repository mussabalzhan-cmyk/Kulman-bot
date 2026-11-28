"""Тексты экранов: карточка дедлайна, сводки дня/недели, оценки."""
from datetime import datetime, time, timedelta

from . import dates, db, grading
from .common import B, esc, kb, local, now_local, progress_bar, sem_start, short
from .texts import PRIORITY, kind_emoji, kind_name


def deadline_line(user, d, now_ts: int, with_subject: bool = True) -> str:
    dt = local(user, d["due_at"])
    now = now_local(user)
    left = d["due_at"] - now_ts
    mark = "❗" if d["priority"] == 3 else ""
    subj = f" · <i>{esc(short(d['subject_name'], 24))}</i>" if with_subject and d["subject_name"] else ""
    if d["status"] == "done":
        when = "сдано"
    else:
        when = dates.human_delta(left)
    return (f"{kind_emoji(d['kind'])}{mark} <b>{esc(short(d['title'], 48))}</b>{subj}\n"
            f"      {dates.fmt_dt(dt, now)} — {when}")


def stages_summary(deadline_id: int) -> tuple[int, int]:
    st = db.subtasks(deadline_id)
    return sum(1 for s in st if s["done"]), len(st)


def deadline_card(user, d) -> str:
    now = now_local(user)
    dt = local(user, d["due_at"])
    lines = [f"{kind_emoji(d['kind'])} <b>{esc(d['title'])}</b>"]
    if d["subject_name"]:
        lines.append(f"📚 {esc(d['subject_name'])}")
    lines.append(f"🏷 {kind_name(d['kind'])} · приоритет {PRIORITY.get(d['priority'], '')}")
    week = dates.week_number(dt.date(), sem_start(user))
    wk = f" · {week}-я неделя" if week and week > 0 else ""
    lines.append(f"📅 {dates.fmt_dt(dt, now)}{wk}")
    if d["status"] == "done":
        done_at = local(user, d["done_at"]) if d["done_at"] else None
        on_time = d["done_at"] and d["done_at"] <= d["due_at"]
        lines.append(f"✅ Сдано {dates.fmt_dt(done_at, now) if done_at else ''}"
                     f"{' — вовремя 👍' if on_time else ''}")
    else:
        left = d["due_at"] - db.now()
        icon = "🔴" if left < 0 else ("🔥" if left < 86400 else "⏳")
        lines.append(f"{icon} {dates.human_delta(left)}")
    done, total = stages_summary(d["id"])
    if total:
        lines.append(f"🧩 Этапы: {done}/{total} {progress_bar(done, total)}")
        nxt = next((s for s in db.subtasks(d["id"]) if not s["done"]), None)
        if nxt:
            when = f" (до {dates.fmt_dt(local(user, nxt['due_at']), now)})" if nxt["due_at"] else ""
            lines.append(f"   ➡️ Следующий: {esc(nxt['title'])}{when}")
    if d["notes"]:
        lines.append(f"📝 {esc(d['notes'])}")
    if d["snooze_at"] and d["status"] == "todo":
        lines.append(f"💤 Напомню {dates.fmt_dt(local(user, d['snooze_at']), now)}")
    return "\n".join(lines)


def deadline_card_kb(d):
    i = d["id"]
    if d["status"] == "done":
        first = [B("↩️ Вернуть в работу", f"dl:undo:{i}")]
    else:
        first = [B("✅ Сдано", f"dl:done:{i}"), B("📅 Перенести", f"dl:mv:{i}")]
    return kb(
        first,
        [B("🧩 Этапы", f"dl:st:{i}"), B("📝 Заметка", f"dl:note:{i}"), B("⭐ Приоритет", f"dl:pr:{i}")],
        [B("✏️ Название", f"dl:ren:{i}"), B("📚 Предмет", f"dl:subj:{i}"), B("🏷 Тип", f"dl:kind:{i}")],
        [B("🗑 Удалить", f"dl:del:{i}"), B("« К списку", "dl:list:a")],
    )


def clash_warning(user, due_at: int, exclude_id: int | None = None) -> str:
    """Предупреждение, если рядом (±48 ч) уже есть другие дедлайны — «горящая неделя»."""
    near = [d for d in db.deadlines_between(user["id"], due_at - 2 * 86400, due_at + 2 * 86400)
            if d["id"] != exclude_id]
    if not near:
        return ""
    now = now_local(user)
    items = "\n".join(f"   • {esc(short(d['title'], 40))} — {dates.fmt_dt(local(user, d['due_at']), now)}"
                      for d in near[:5])
    return f"\n\n⚠️ <b>Рядом ещё {len(near)} дедл.</b> (±2 дня) — начни заранее:\n{items}"


def _day_bounds(user, day_offset: int = 0) -> tuple[int, int]:
    now = now_local(user)
    start = datetime.combine(now.date() + timedelta(days=day_offset), time(0, 0), tzinfo=now.tzinfo)
    return int(start.timestamp()), int((start + timedelta(days=1)).timestamp())


def classes_for(user, day) -> list:
    week = dates.week_number(day, sem_start(user))
    parity = None if week is None else (1 if week % 2 == 1 else 2)
    out = []
    for c in db.classes(user["id"]):
        if c["weekday"] != day.weekday():
            continue
        if c["parity"] and parity and c["parity"] != parity:
            continue
        out.append(c)
    return out


def class_line(c) -> str:
    end = f"–{c['end_t']}" if c["end_t"] else ""
    room = f" · ауд. {esc(c['room'])}" if c["room"] else ""
    par = {1: " (числ.)", 2: " (знам.)"}.get(c["parity"], "")
    return f"🕑 {c['start_t']}{end} {esc(c['subject_name'] or 'Пара')}{room}{par}"


def week_header(user, day) -> str:
    week = dates.week_number(day, sem_start(user))
    if week is None or week < 1:
        return ""
    return f"{week}-я учебная неделя · {'числитель' if week % 2 == 1 else 'знаменатель'}"


def today_text(user, greeting: bool = False) -> str:
    now = now_local(user)
    now_ts = db.now()
    uid = user["id"]
    hdr = f"{dates.WD_FULL[now.weekday()]}, {dates.fmt_date(now.date())}"
    wh = week_header(user, now.date())
    parts = [("☀️ Доброе утро! " if greeting else "📅 ") + f"<b>{hdr}</b>" + (f"\n<i>{wh}</i>" if wh else "")]

    cls = classes_for(user, now.date())
    if cls:
        parts.append("<b>Пары сегодня</b>\n" + "\n".join(class_line(c) for c in cls))

    overdue = [d for d in db.active_deadlines(uid) if d["due_at"] < now_ts]
    if overdue:
        parts.append("🔴 <b>Просрочено</b>\n" + "\n".join(deadline_line(user, d, now_ts) for d in overdue[:8]))

    s0, e0 = _day_bounds(user, 0)
    _, e1 = _day_bounds(user, 1)
    today = [d for d in db.deadlines_between(uid, max(s0, now_ts), e0)]
    tomorrow = db.deadlines_between(uid, e0, e1)
    if today:
        parts.append("🔥 <b>Сегодня</b>\n" + "\n".join(deadline_line(user, d, now_ts) for d in today))
    if tomorrow:
        parts.append("⏭ <b>Завтра</b>\n" + "\n".join(deadline_line(user, d, now_ts) for d in tomorrow))

    stages = db.open_stages_until(uid, e0)
    if stages:
        lines = []
        for s in stages[:8]:
            late = " ⚠️" if s["due_at"] < s0 else ""
            lines.append(f"🧩 {esc(short(s['title'], 45))} — <i>{esc(short(s['deadline_title'], 25))}</i>{late}")
        parts.append("<b>Этапы проектов к сегодняшнему дню</b>\n" + "\n".join(lines))

    soon = db.deadlines_between(uid, e1, e1 + 5 * 86400)
    if soon:
        parts.append("📆 <b>Ближайшие дни</b>\n" + "\n".join(deadline_line(user, d, now_ts) for d in soon[:6]))

    if len(parts) == 1:
        parts.append("Сегодня ни пар, ни дедлайнов в расписании — хороший день, чтобы продвинуть проект 🏗")
    return "\n\n".join(parts)


def week_text(user, title: str = "🗓 <b>План на 7 дней</b>") -> str:
    now = now_local(user)
    now_ts = db.now()
    uid = user["id"]
    parts = [title]
    overdue = [d for d in db.active_deadlines(uid) if d["due_at"] < now_ts]
    if overdue:
        parts.append(f"🔴 Просрочено: <b>{len(overdue)}</b> — загляни в «📌 Дедлайны»")
    total = 0
    for i in range(7):
        day = now.date() + timedelta(days=i)
        s, e = _day_bounds(user, i)
        items = db.deadlines_between(uid, max(s, now_ts) if i == 0 else s, e)
        cls = classes_for(user, day)
        if not items and not cls:
            continue
        label = "Сегодня" if i == 0 else ("Завтра" if i == 1 else f"{dates.WD_FULL[day.weekday()]}")
        block = [f"<b>{label}, {day.day} {dates.MON_SHORT[day.month - 1]}</b>"
                 + (f" · {len(cls)} пар" if cls else "")]
        for d in items:
            total += 1
            mark = "❗" if d["priority"] == 3 else ""
            subj = f" · <i>{esc(short(d['subject_name'], 22))}</i>" if d["subject_name"] else ""
            block.append(f"  {kind_emoji(d['kind'])}{mark} {local(user, d['due_at']):%H:%M} "
                         f"{esc(short(d['title'], 40))}{subj}")
        parts.append("\n".join(block))
    if total == 0:
        parts.append("На ближайшие 7 дней дедлайнов нет ✨")
    elif total >= 4:
        parts.append(f"⚠️ Насыщенная неделя: <b>{total}</b> дедлайнов. Раздели большие работы на этапы (🧩).")
    return "\n\n".join(parts)


def grades_overview(user) -> str:
    w = user["exam_weight"] or 40
    subs = db.subjects(user["id"])
    if not subs:
        return "📊 Пока нет предметов. Добавь их в «📚 Предметы»."
    lines = [f"📊 <b>Оценки</b> (итог = РД×{100 - w}% + экзамен×{w}%)\n"]
    finals = []
    predicted = []
    for s in subs:
        rd = grading.admission(s["rk1"], s["rk2"])
        fin = grading.final_score(s["rk1"], s["rk2"], s["exam"], w)
        f = lambda v: "—" if v is None else f"{v:g}"
        row = f"<b>{esc(short(s['name'], 34))}</b> ({s['credits']} кр.)\n   РК1 {f(s['rk1'])} · РК2 {f(s['rk2'])} · Экз {f(s['exam'])}"
        if fin is not None:
            let, gp, _ = grading.letter(fin)
            row += f" → <b>{grading.round_half_up(fin)} {let}</b> ({gp:.2f})"
            finals.append((fin, s["credits"]))
        elif rd is not None:
            ok = "✅ допуск" if rd >= 50 else "❌ нет допуска"
            row += f"\n   РД {rd:g} {ok}"
            predicted.append((rd, s["credits"]))
        lines.append(row)
    g = grading.gpa(finals)
    if g is not None:
        lines.append(f"\n🎓 <b>GPA за семестр: {g:.2f}</b> (по {len(finals)} предм.)")
    pg = grading.gpa(finals + predicted)
    if predicted and pg is not None:
        lines.append(f"🔮 Прогноз GPA, если экзамены = РД: <b>{pg:.2f}</b>")
    lines.append("\nНажми на предмет, чтобы ввести баллы и посчитать, сколько нужно на экзамене.")
    return "\n".join(lines)


def subject_grades_text(user, s) -> str:
    w = user["exam_weight"] or 40
    f = lambda v: "—" if v is None else f"{v:g}"
    lines = [f"📊 <b>{esc(s['name'])}</b> ({s['credits']} кр.)",
             f"РК1: <b>{f(s['rk1'])}</b> · РК2: <b>{f(s['rk2'])}</b> · Экзамен: <b>{f(s['exam'])}</b>"]
    for label, v in (("РК1", s["rk1"]), ("РК2", s["rk2"])):
        if v is not None and v < 50:
            lines.append(f"⚠️ {label} ниже 50 — уточни у эдвайзера условия допуска")
    rd = grading.admission(s["rk1"], s["rk2"])
    if rd is not None:
        lines.append(f"Рейтинг допуска: <b>{rd:g}</b> {'✅ допущен' if rd >= 50 else '❌ ниже 50 — нет допуска'}")
    fin = grading.final_score(s["rk1"], s["rk2"], s["exam"], w)
    if fin is not None:
        let, gp, trad = grading.letter(fin)
        lines.append(f"\n🏁 Итог: <b>{grading.round_half_up(fin)}</b> → <b>{let}</b> · GPA {gp:.2f} · {trad}")
    elif rd is not None and rd >= 50:
        lines.append("\n🎯 <b>Сколько нужно на экзамене:</b>")
        for let, minimum, need in grading.needed_table(rd, w):
            if need is None:
                lines.append(f"  {let} ({minimum}+): недостижимо")
                continue
            lines.append(f"  {let} ({minimum}+): ≥ <b>{need}</b>" + (" (минимум для сдачи)" if need == 50 else ""))
            if need == 50:
                break
    lines.append("\nВведи баллы через пробел: <code>РК1 РК2 Экзамен</code>\n"
                 "Например <code>85 90</code> или <code>85 90 78</code>. Прочерк <code>-</code> — нет оценки.")
    return "\n".join(lines)

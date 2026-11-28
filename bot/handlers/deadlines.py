"""Дедлайны: список, карточка, добавление, этапы, перенос, статистика."""
from datetime import datetime, timedelta

from telegram import Update

from .. import dates, db, rewards, views
from ..common import (B, Ctx, esc, grid, guess_subject, kb, local, now_local, say, sem_start, set_state,
                      short, show, state, user_of)
from ..texts import DATE_HINT, KINDS, TEMPLATES, kind_emoji, kind_name


# ---------- список ----------

async def show_list(update: Update, context: Ctx, flt: str = "a") -> None:
    user = user_of(update)
    uid = user["id"]
    now_ts = db.now()
    buttons_items = []
    if flt == "d":
        rows = db.done_deadlines(uid)
        text = ["✅ <b>Выполненные</b> (последние 25)\n"]
        for i, d in enumerate(rows, 1):
            text.append(f"{i}. {views.deadline_line(user, d, now_ts)}")
            buttons_items.append(B(str(i), f"dl:o:{d['id']}"))
        if not rows:
            text.append("Пока ничего не сдано — всё впереди 💪")
    else:
        subject_id = int(flt[1:]) if flt.startswith("s") and flt[1:].isdigit() else None
        rows = db.active_deadlines(uid, subject_id)
        title = "📌 <b>Активные дедлайны</b>"
        if subject_id:
            s = db.subject(uid, subject_id)
            title = f"📌 <b>{esc(s['name']) if s else 'Предмет'}</b>"
        text = [title]
        if not rows:
            text.append("\nНет активных дедлайнов 🎉\nДобавь: «➕ Добавить» или просто напиши, например:\n"
                        "<code>Эскиз фасада до пт 10:00</code>")
        now = now_local(user)
        end_today = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), tzinfo=now.tzinfo)
        groups = [
            ("🔴 Просрочено", lambda d: d["due_at"] < now_ts),
            ("🔥 Сегодня и завтра", lambda d: d["due_at"] < end_today.timestamp() + 86400),
            ("📆 Ближайшие 7 дней", lambda d: d["due_at"] < now_ts + 7 * 86400),
            ("🗂 Позже", lambda d: True),
        ]
        idx = 0
        remaining = list(rows)
        for label, cond in groups:
            chunk = [d for d in remaining if cond(d)]
            remaining = [d for d in remaining if not cond(d)]
            if not chunk:
                continue
            text.append(f"\n<b>{label}</b>")
            for d in chunk:
                idx += 1
                done, total = views.stages_summary(d["id"])
                st = f" 🧩{done}/{total}" if total else ""
                text.append(f"{idx}. {views.deadline_line(user, d, now_ts, with_subject=not subject_id)}{st}")
                if idx <= 48:
                    buttons_items.append(B(str(idx), f"dl:o:{d['id']}"))
    rows_kb = grid(buttons_items, 8)
    rows_kb.append([B("➕ Добавить", "ad:new"), B("📚 По предмету", "dl:bysub"),
                    B("📌 Активные" if flt == "d" else "✅ Сданные", "dl:list:a" if flt == "d" else "dl:list:d")])
    rows_kb.append([B("📈 Статистика", "dl:stats"), B("📤 В календарь", "se:ics")])
    if len(text) > 1 and buttons_items:
        text.append("\n<i>Нажми номер, чтобы открыть карточку.</i>")
    await show(update, "\n".join(text), kb(*rows_kb))


async def open_card(update: Update, context: Ctx, deadline_id: int, prefix: str = "", edit: bool = True) -> None:
    user = user_of(update)
    d = db.deadline(user["id"], deadline_id)
    if not d:
        await show(update, "Дедлайн не найден (возможно, удалён).", kb([B("« К списку", "dl:list:a")]))
        return
    await show(update, prefix + views.deadline_card(user, d), views.deadline_card_kb(d), edit=edit)


# ---------- добавление (мастер) ----------

async def start_add(update: Update, context: Ctx, subject_id: int | None = None) -> None:
    user = user_of(update)
    set_state(context, "add", subject_id=subject_id)
    if subject_id is None:
        subs = db.subjects(user["id"])
        if subs:
            btns = [B(short(s["name"], 30), f"ad:s:{s['id']}") for s in subs]
            rows = grid(btns, 2) + [[B("Без предмета", "ad:s:0"), B("✖️ Отмена", "ad:x")]]
            await show(update, "➕ <b>Новый дедлайн</b>\n\nПо какому предмету?", kb(*rows))
            return
    await _ask_kind(update, context)


async def _ask_kind(update: Update, context: Ctx) -> None:
    btns = [B(f"{e} {n}", f"ad:k:{code}") for code, (e, n) in KINDS.items()]
    await show(update, "Что за работа?", kb(*grid(btns, 2), [B("✖️ Отмена", "ad:x")]))


async def _ask_title(update: Update, context: Ctx) -> None:
    _, sd = state(context)
    name = kind_name(sd.get("kind"))
    set_state(context, "add_title", **sd)
    await show(update, f"{kind_emoji(sd.get('kind'))} Напиши название работы.\n"
                       f"Например: <i>Эскиз главного фасада</i>, <i>Подача 2 этапа</i>.",
               kb([B(f"Оставить «{name}»", "ad:t")], [B("✖️ Отмена", "ad:x")]))


async def _ask_date(update: Update, context: Ctx) -> None:
    _, sd = state(context)
    set_state(context, "add_date", **sd)
    await show(update, f"📅 Когда срок для «<b>{esc(sd['title'])}</b>»?\n\n{DATE_HINT}",
               kb([B("Сегодня 23:59", "ad:d:0"), B("Завтра 9:00", "ad:d:t9"), B("Завтра 23:59", "ad:d:1")],
                  [B("Через 3 дня", "ad:d:3"), B("Через неделю", "ad:d:7"), B("Через 2 нед.", "ad:d:14")],
                  [B("✖️ Отмена", "ad:x")]))


async def _save_new(update: Update, context: Ctx, due: datetime) -> None:
    user = user_of(update)
    _, sd = state(context)
    set_state(context, None)
    did = db.add_deadline(user["id"], sd["title"], int(due.timestamp()), sd.get("kind") or "other",
                          sd.get("subject_id") or None, sd.get("priority", 2))
    await _after_create(update, context, did)


async def _after_create(update: Update, context: Ctx, did: int) -> None:
    user = user_of(update)
    d = db.deadline(user["id"], did)
    text = "✅ <b>Дедлайн добавлен</b>\n\n" + views.deadline_card(user, d)
    if d["due_at"] < db.now():
        text += "\n\n⚠️ Эта дата уже прошла — проверь, правильно ли указан срок."
    text += views.clash_warning(user, d["due_at"], d["id"])
    markup = views.deadline_card_kb(d)
    if d["kind"] in TEMPLATES and d["due_at"] - db.now() > 2 * 86400:
        rows = [[B("🧩 Разбить на этапы со сроками", f"dl:tpl:{did}")]] + list(markup.inline_keyboard)
        markup = kb(*rows)
    await show(update, text, markup)


# ---------- быстрое добавление из текста ----------

async def quick_add(update: Update, context: Ctx, text: str, explicit: bool = False) -> bool:
    user = user_of(update)
    now = now_local(user)
    parts = [p.strip() for p in text.replace("|", ";").split(";")]
    if len(parts) >= 2:
        parsed = dates.extract(parts[1], now, sem_start(user), allow_time_only=True)
        title = parts[0]
        subj_hint = parts[2] if len(parts) > 2 else title
    else:
        parsed = dates.extract(text, now, sem_start(user))
        title = parsed.rest
        subj_hint = text
    if parsed.dt is None:
        if parsed.week and not sem_start(user):
            await say(update, "Вижу учебную неделю, но не знаю дату начала семестра.\n"
                              "Укажи её: ⚙️ Настройки → 🗓 Начало семестра.")
            return True
        if explicit:
            await say(update, f"Не нашёл дату в сообщении 🤔\n\n{DATE_HINT}\n\n"
                              "Формат: <code>/add Название; дата</code>")
            return True
        return False
    if not title:
        title = "Дедлайн"
    from ..syllabus import detect_kind
    kind = detect_kind(title) or "other"
    subject_id = guess_subject(user["id"], subj_hint)
    context.user_data["qa"] = {"title": title, "due": int(parsed.dt.timestamp()), "kind": kind,
                               "subject_id": subject_id}
    s = db.subject(user["id"], subject_id) if subject_id else None
    lines = ["Создать дедлайн?\n",
             f"{kind_emoji(kind)} <b>{esc(title)}</b>",
             f"📚 {esc(s['name'])}" if s else "📚 без предмета",
             f"📅 {dates.fmt_dt(parsed.dt, now)} ({dates.human_delta(parsed.dt.timestamp() - db.now())})"]
    await say(update, "\n".join(lines),
              kb([B("✅ Создать", "qa:ok"), B("✖️ Нет", "qa:x")]))
    return True


# ---------- этапы ----------

async def show_stages(update: Update, context: Ctx, did: int) -> None:
    user = user_of(update)
    d = db.deadline(user["id"], did)
    if not d:
        return
    now = now_local(user)
    st = db.subtasks(did)
    lines = [f"🧩 <b>Этапы:</b> {esc(d['title'])}\n"]
    btns = []
    for i, s in enumerate(st, 1):
        when = ""
        if s["due_at"]:
            late = " ⚠️" if (not s["done"] and s["due_at"] < db.now()) else ""
            when = f" — <i>{dates.fmt_dt(local(user, s['due_at']), now, with_wd=False)}</i>{late}"
        lines.append(f"{'✅' if s['done'] else '⬜'} {i}. {esc(s['title'])}{when}")
        btns.append(B(f"{'✅' if s['done'] else '⬜'} {i}", f"st:t:{s['id']}"))
    if not st:
        lines.append("Этапов пока нет. Добавь свои или используй шаблон для архитектурной работы.")
    else:
        done = sum(1 for s in st if s["done"])
        lines.append(f"\nГотово {done}/{len(st)} {views.progress_bar(done, len(st), 10)}")
    rows = grid(btns, 5)
    extra = [B("➕ Этап", f"st:add:{did}")]
    if st:
        extra.append(B("➖ Удалить этап", f"st:rm:{did}"))
    else:
        extra.append(B("📋 Шаблон этапов", f"dl:tpl:{did}"))
    rows.append(extra)
    rows.append([B("« К дедлайну", f"dl:o:{did}")])
    await show(update, "\n".join(lines), kb(*rows))


def create_template(user, d) -> int:
    template = TEMPLATES.get(d["kind"]) or TEMPLATES["project"]
    start = db.now()
    span = max(d["due_at"] - start, 3600)
    tz = now_local(user).tzinfo
    count = 0
    for title, frac in template:
        ts = start + int(span * frac)
        dt = datetime.fromtimestamp(ts, tz)
        # промежуточные этапы — к 21:00 того дня, но не позже самого дедлайна
        dt = dt.replace(hour=21, minute=0, second=0, microsecond=0)
        ts = min(int(dt.timestamp()), d["due_at"])
        db.add_subtask(d["id"], title, ts)
        count += 1
    return count


# ---------- статистика ----------

async def show_stats(update: Update, context: Ctx) -> None:
    user = user_of(update)
    uid = user["id"]
    now_ts = db.now()
    all_rows = db.q("SELECT * FROM deadlines WHERE user_id=?", (uid,))
    done = [d for d in all_rows if d["status"] == "done"]
    active = [d for d in all_rows if d["status"] == "todo"]
    overdue = [d for d in active if d["due_at"] < now_ts]
    on_time = [d for d in done if d["done_at"] and d["done_at"] <= d["due_at"]]
    week_done = [d for d in done if d["done_at"] and d["done_at"] >= now_ts - 7 * 86400]
    lines = ["📈 <b>Статистика</b>\n",
             f"Активных: <b>{len(active)}</b> (просрочено {len(overdue)})",
             f"Сдано всего: <b>{len(done)}</b>, за 7 дней: {len(week_done)}"]
    if done:
        lines.append(f"Вовремя: <b>{round(100 * len(on_time) / len(done))}%</b>")
    by_subj = db.q(
        "SELECT COALESCE(s.name, 'Без предмета') AS n, COUNT(*) AS c FROM deadlines d "
        "LEFT JOIN subjects s ON s.id=d.subject_id WHERE d.user_id=? AND d.status='todo' "
        "GROUP BY n ORDER BY c DESC", (uid,))
    if by_subj:
        lines.append("\n<b>Нагрузка по предметам</b>")
        lines += [f"  {esc(short(r['n'], 34))}: {r['c']}" for r in by_subj]
    by_kind = db.q("SELECT kind, COUNT(*) AS c FROM deadlines WHERE user_id=? AND status='done' "
                   "GROUP BY kind ORDER BY c DESC", (uid,))
    if by_kind:
        lines.append("\n<b>Сдано по типам</b>")
        lines += [f"  {kind_emoji(r['kind'])} {kind_name(r['kind'])}: {r['c']}" for r in by_kind]
    await show(update, "\n".join(lines), kb([B("« К списку", "dl:list:a")]))


# ---------- обработка кнопок ----------

async def on_callback(update: Update, context: Ctx, parts: list[str]) -> None:
    user = user_of(update)
    uid = user["id"]
    prefix, action = parts[0], parts[1] if len(parts) > 1 else ""
    arg = parts[2] if len(parts) > 2 else ""

    if prefix == "ad":
        _, sd = state(context)
        if action == "new":
            await start_add(update, context)
        elif action == "sub":  # добавить сразу к предмету
            await start_add(update, context, int(arg))
        elif action == "x":
            set_state(context, None)
            await show(update, "Отменено.")
        elif action == "s":
            sd["subject_id"] = int(arg) or None
            set_state(context, "add", **sd)
            await _ask_kind(update, context)
        elif action == "k":
            sd["kind"] = arg
            set_state(context, "add", **sd)
            await _ask_title(update, context)
        elif action == "t":
            if "kind" not in sd:
                await start_add(update, context)
                return
            sd["title"] = kind_name(sd.get("kind"))
            set_state(context, "add", **sd)
            await _ask_date(update, context)
        elif action == "d":
            if "title" not in sd:
                await start_add(update, context)
                return
            now = now_local(user)
            if arg == "t9":
                due = datetime.combine(now.date() + timedelta(days=1), datetime.min.time().replace(hour=9),
                                       tzinfo=now.tzinfo)
            else:
                due = datetime.combine(now.date() + timedelta(days=int(arg)), dates.DEFAULT_TIME, tzinfo=now.tzinfo)
            await _save_new(update, context, due)
        return

    if prefix == "qa":
        data = context.user_data.pop("qa", None)
        if action == "ok" and data:
            did = db.add_deadline(uid, data["title"], data["due"], data["kind"], data["subject_id"])
            await _after_create(update, context, did)
        else:
            await show(update, "Хорошо, не создаю.")
        return

    if prefix == "st":
        if action == "t":
            s = db.subtask_owned(uid, int(arg))
            if s:
                db.ex("UPDATE subtasks SET done=? WHERE id=?", (0 if s["done"] else 1, s["id"]))
                if not s["done"]:
                    rewards.award(uid, "stage", s["id"])
                    rewards.check_achievements(uid)
                await show_stages(update, context, s["deadline_id"])
                st = db.subtasks(s["deadline_id"])
                if st and all(x["done"] for x in st):
                    d = db.deadline(uid, s["deadline_id"])
                    if d and d["status"] == "todo":
                        await say(update, "🎉 Все этапы готовы! Отметить работу сданной?",
                                  kb([B("✅ Да, сдано", f"dl:done:{d['id']}"), B("Ещё нет", f"dl:o:{d['id']}")]))
        elif action == "add":
            set_state(context, "st_add", did=int(arg))
            await say(update, "Напиши этап (можно со сроком), например:\n<code>Разрезы 1-1, 2-2 до 12.12</code>\n"
                              "Можно несколько — каждый с новой строки.")
        elif action == "rm":
            set_state(context, "st_rm", did=int(arg))
            await say(update, "Напиши номер этапа, который удалить (или несколько через пробел).")
        return

    # ---- prefix == "dl" ----
    if action == "list":
        await show_list(update, context, arg or "a")
        return
    if action == "stats":
        await show_stats(update, context)
        return
    if action == "bysub":
        subs = db.subjects(uid)
        if not subs:
            await show(update, "Предметов пока нет.", kb([B("« К списку", "dl:list:a")]))
            return
        btns = []
        for s in subs:
            n = len(db.active_deadlines(uid, s["id"]))
            btns.append(B(f"{short(s['name'], 26)} ({n})", f"dl:list:s{s['id']}"))
        await show(update, "Выбери предмет:", kb(*grid(btns, 2), [B("« К списку", "dl:list:a")]))
        return

    did = int(arg) if arg.isdigit() else 0
    d = db.deadline(uid, did)
    if not d:
        await show(update, "Дедлайн не найден (возможно, удалён).", kb([B("« К списку", "dl:list:a")]))
        return

    if action == "o":
        await open_card(update, context, did)
    elif action == "done":
        db.update_deadline(uid, did, status="done", done_at=db.now(), snooze_at=None)
        late = d["due_at"] < db.now()
        gained = rewards.on_deadline_done(uid, d)
        new = rewards.check_achievements(uid)
        msg = "✅ <b>Сдано!</b> " + ("Лучше поздно, чем никогда 🙂" if late else "Отличная работа 🔥")
        if gained:
            msg += f"\n🪙 +{gained} — питомец радуется"
        for a in new:
            msg += f"\n🏅 Достижение: {a['icon']} {a['title']}"
        msg += "\n\n"
        await open_card(update, context, did, prefix=msg)
    elif action == "undo":
        db.update_deadline(uid, did, status="todo", done_at=None)
        await open_card(update, context, did, prefix="↩️ Вернул в работу.\n\n")
    elif action == "mv":
        set_state(context, "dl_move", did=did)
        now = now_local(user)
        await say(update, f"📅 Новый срок для «<b>{esc(d['title'])}</b>»?\n"
                          f"Сейчас: {dates.fmt_dt(local(user, d['due_at']), now)}\n\n{DATE_HINT}",
                  kb([B("+1 день", f"dl:shift:{did}:1"), B("+3 дня", f"dl:shift:{did}:3"),
                     B("+неделя", f"dl:shift:{did}:7")]))
    elif action == "shift":
        days = int(parts[3]) if len(parts) > 3 else 1
        base = max(d["due_at"], db.now())  # просроченный переносим от текущего момента
        db.reschedule_deadline(uid, did, base + days * 86400)
        set_state(context, None)
        await open_card(update, context, did, prefix="📅 Срок перенесён.\n\n")
    elif action == "ren":
        set_state(context, "dl_ren", did=did)
        await say(update, "Напиши новое название:")
    elif action == "note":
        set_state(context, "dl_note", did=did)
        await say(update, "Напиши заметку (требования, формат листа, масштаб, ссылка на ТЗ…).\n"
                          "Отправь <code>-</code>, чтобы удалить заметку.")
    elif action == "pr":
        nxt = {1: 2, 2: 3, 3: 1}.get(d["priority"], 2)
        db.update_deadline(uid, did, priority=nxt)
        await open_card(update, context, did)
    elif action == "subj":
        subs = db.subjects(uid)
        btns = [B(short(s["name"], 30), f"dl:ss:{did}:{s['id']}") for s in subs]
        await show(update, "Выбери предмет:", kb(*grid(btns, 2), [B("Без предмета", f"dl:ss:{did}:0")],
                                                 [B("« Назад", f"dl:o:{did}")]))
    elif action == "ss":
        sid = int(parts[3]) if len(parts) > 3 else 0
        db.update_deadline(uid, did, subject_id=sid or None)
        await open_card(update, context, did)
    elif action == "kind":
        btns = [B(f"{e} {n}", f"dl:sk:{did}:{code}") for code, (e, n) in KINDS.items()]
        await show(update, "Тип работы:", kb(*grid(btns, 2), [B("« Назад", f"dl:o:{did}")]))
    elif action == "sk":
        db.update_deadline(uid, did, kind=parts[3] if len(parts) > 3 else "other")
        await open_card(update, context, did)
    elif action == "del":
        await show(update, f"Удалить «<b>{esc(d['title'])}</b>» вместе с этапами? Это нельзя отменить.",
                   kb([B("🗑 Да, удалить", f"dl:delok:{did}"), B("Отмена", f"dl:o:{did}")]))
    elif action == "delok":
        db.delete_deadline(uid, did)
        await show(update, "🗑 Удалено.", kb([B("« К списку", "dl:list:a")]))
    elif action == "st":
        await show_stages(update, context, did)
    elif action == "tpl":
        if db.subtasks(did):
            await show_stages(update, context, did)
            return
        n = create_template(user, d)
        await show_stages(update, context, did)
        await say(update, f"📋 Добавил {n} этапов с промежуточными сроками — они будут в утренней сводке. "
                          f"Сроки можно поправить: удали лишнее или добавь своё.")
    elif action == "sn":
        what = parts[3] if len(parts) > 3 else "60"
        now = now_local(user)
        if what == "tm":
            hh, mm = (int(x) for x in (user["morning"] or "08:00").split(":"))
            at = datetime.combine(now.date() + timedelta(days=1), datetime.min.time().replace(hour=hh, minute=mm),
                                  tzinfo=now.tzinfo)
            ts = int(at.timestamp())
        else:
            ts = db.now() + int(what) * 60
        db.update_deadline(uid, did, snooze_at=ts)
        await show(update, f"💤 Напомню {dates.fmt_dt(local(user, ts), now)} — «{esc(d['title'])}»",
                   kb([B("📂 Открыть", f"dl:o:{did}")]))


# ---------- текстовые шаги ----------

async def on_state_text(update: Update, context: Ctx, st: str, sd: dict, text: str) -> None:
    user = user_of(update)
    uid = user["id"]
    now = now_local(user)

    if st == "add_title":
        sd["title"] = text[:200]
        set_state(context, "add", **sd)
        # если в названии уже есть дата — сразу сохраняем
        parsed = dates.extract(text, now, sem_start(user))
        if parsed.dt and parsed.rest:
            sd["title"] = parsed.rest
            set_state(context, "add", **sd)
            await _save_new(update, context, parsed.dt)
            return
        await _ask_date(update, context)
    elif st == "add_date":
        dt = dates.parse(text, now, sem_start(user))
        if not dt:
            hint = ""
            if dates.extract(text, now).week and not sem_start(user):
                hint = "\n\nДля «N неделя» укажи начало семестра в ⚙️ Настройках."
            await say(update, f"Не понял дату 🤔{hint}\n\n{DATE_HINT}")
            return
        await _save_new(update, context, dt)
    elif st == "dl_move":
        dt = dates.parse(text, now, sem_start(user))
        if not dt:
            await say(update, f"Не понял дату 🤔\n\n{DATE_HINT}")
            return
        db.reschedule_deadline(uid, sd["did"], int(dt.timestamp()))
        set_state(context, None)
        warn = views.clash_warning(user, int(dt.timestamp()), sd["did"])
        await open_card(update, context, sd["did"], prefix=f"📅 Срок перенесён.{warn}\n\n", edit=False)
    elif st == "dl_ren":
        db.update_deadline(uid, sd["did"], title=text[:200])
        set_state(context, None)
        await open_card(update, context, sd["did"], edit=False)
    elif st == "dl_note":
        db.update_deadline(uid, sd["did"], notes=None if text.strip() == "-" else text[:1500])
        set_state(context, None)
        await open_card(update, context, sd["did"], edit=False)
    elif st == "st_add":
        d = db.deadline(uid, sd["did"])
        if not d:
            set_state(context, None)
            return
        for line in [l.strip() for l in text.splitlines() if l.strip()]:
            parsed = dates.extract(line, now, sem_start(user))
            title = parsed.rest if parsed.dt and parsed.rest else line
            due = min(int(parsed.dt.timestamp()), d["due_at"]) if parsed.dt else None
            db.add_subtask(d["id"], title, due)
        set_state(context, None)
        await show_stages(update, context, d["id"])
    elif st == "st_rm":
        st_rows = db.subtasks(sd["did"])
        nums = {int(x) for x in text.replace(",", " ").split() if x.isdigit()}
        for i, s in enumerate(st_rows, 1):
            if i in nums:
                db.ex("DELETE FROM subtasks WHERE id=?", (s["id"],))
        set_state(context, None)
        await show_stages(update, context, sd["did"])


STATES = {"add_title", "add_date", "dl_move", "dl_ren", "dl_note", "st_add", "st_rm"}

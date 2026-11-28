"""Резервная копия (JSON) и восстановление."""
import json

from telegram import Update

from .. import db
from ..common import B, Ctx, kb, say, show, user_of

MARK = "kazgasa_deadline_bot_backup"
USER_FIELDS = ("tz", "morning", "digest_on", "weekly_on", "offsets", "sem_start", "exam_weight", "theme", "accent")


def make_backup(uid: int) -> bytes:
    u = db.get_user(uid)
    subs = [dict(r) for r in db.q("SELECT * FROM subjects WHERE user_id=?", (uid,))]
    dls = [dict(r) for r in db.q("SELECT * FROM deadlines WHERE user_id=?", (uid,))]
    sts = [dict(r) for r in db.q(
        "SELECT t.* FROM subtasks t JOIN deadlines d ON d.id=t.deadline_id WHERE d.user_id=?", (uid,))]
    cls = [dict(r) for r in db.q("SELECT * FROM classes WHERE user_id=?", (uid,))]
    data = {MARK: 1, "settings": {k: u[k] for k in USER_FIELDS},
            "subjects": subs, "deadlines": dls, "subtasks": sts, "classes": cls}
    return json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")


def restore(uid: int, data: dict) -> tuple[int, int]:
    c = db.conn()
    with c:
        c.execute("DELETE FROM deadlines WHERE user_id=?", (uid,))
        c.execute("DELETE FROM classes WHERE user_id=?", (uid,))
        c.execute("DELETE FROM subjects WHERE user_id=?", (uid,))
        settings = {k: v for k, v in (data.get("settings") or {}).items() if k in USER_FIELDS}
        if settings:
            cols = ", ".join(f"{k}=?" for k in settings)
            c.execute(f"UPDATE users SET {cols} WHERE id=?", (*settings.values(), uid))
        sub_map, dl_map = {}, {}
        for s in data.get("subjects", []):
            cur = c.execute(
                "INSERT INTO subjects(user_id, name, teacher, credits, rk1, rk2, exam, syllabus_file_id, "
                "syllabus_name, notes, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (uid, s["name"], s.get("teacher"), s.get("credits", 5), s.get("rk1"), s.get("rk2"), s.get("exam"),
                 s.get("syllabus_file_id"), s.get("syllabus_name"), s.get("notes"), s.get("created_at")))
            sub_map[s["id"]] = cur.lastrowid
        for d in data.get("deadlines", []):
            cur = c.execute(
                "INSERT INTO deadlines(user_id, subject_id, title, kind, due_at, priority, status, done_at, notes, "
                "remind_base, overdue_sent, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (uid, sub_map.get(d.get("subject_id")), d["title"], d.get("kind", "other"), d["due_at"],
                 d.get("priority", 2), d.get("status", "todo"), d.get("done_at"), d.get("notes"),
                 db.now(), d.get("overdue_sent", 0), d.get("created_at")))
            dl_map[d["id"]] = cur.lastrowid
        for t in data.get("subtasks", []):
            if t.get("deadline_id") in dl_map:
                c.execute("INSERT INTO subtasks(deadline_id, title, due_at, done, pos) VALUES (?,?,?,?,?)",
                          (dl_map[t["deadline_id"]], t["title"], t.get("due_at"), t.get("done", 0), t.get("pos", 0)))
        for cl in data.get("classes", []):
            c.execute("INSERT INTO classes(user_id, subject_id, weekday, start_t, end_t, room, parity) "
                      "VALUES (?,?,?,?,?,?,?)",
                      (uid, sub_map.get(cl.get("subject_id")), cl["weekday"], cl["start_t"], cl.get("end_t"),
                       cl.get("room"), cl.get("parity", 0)))
    return len(sub_map), len(dl_map)


async def send_backup(update: Update, context: Ctx) -> None:
    user = user_of(update)
    await update.effective_chat.send_document(
        make_backup(user["id"]), filename="kazgasa_backup.json",
        caption="💾 Резервная копия. Чтобы восстановить — просто пришли этот файл боту.")


async def on_backup_file(update: Update, context: Ctx) -> None:
    doc = update.message.document
    if doc.file_size and doc.file_size > 5 * 1024 * 1024:
        await say(update, "Файл слишком большой для резервной копии.")
        return
    tg_file = await context.bot.get_file(doc.file_id)
    raw = bytes(await tg_file.download_as_bytearray())
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        await say(update, "Это не похоже на резервную копию бота.")
        return
    if not isinstance(data, dict) or data.get(MARK) != 1:
        await say(update, "Это не похоже на резервную копию бота.")
        return
    context.user_data["restore"] = data
    await say(update, f"Восстановить из копии? Предметов: {len(data.get('subjects', []))}, "
                      f"дедлайнов: {len(data.get('deadlines', []))}.\n"
                      "⚠️ Текущие данные будут заменены.",
              kb([B("♻️ Восстановить", "bk:ok"), B("Отмена", "bk:x")]))


async def on_callback(update: Update, context: Ctx, parts: list[str]) -> None:
    user = user_of(update)
    data = context.user_data.pop("restore", None)
    if parts[1] == "ok" and data:
        try:
            ns, nd = restore(user["id"], data)
        except Exception:
            await show(update, "Не удалось восстановить — файл повреждён. Данные не изменены.")
            return
        await show(update, f"♻️ Восстановлено: предметов {ns}, дедлайнов {nd}.")
    else:
        await show(update, "Отменено.")

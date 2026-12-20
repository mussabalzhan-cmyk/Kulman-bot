"""HTTP API и раздача файлов Mini App. Работает в том же процессе, что и бот."""
import contextlib
import logging
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .. import ai, dates, db, grading, rewards, syllabus
from ..common import local, sem_start, tz_of
from ..config import ALLOWED_USER_IDS, BOT_TOKEN
from ..handlers.deadlines import create_template
from ..texts import KINDS, kind_emoji, kind_name
from .auth import verify_init_data

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
DEV_USER_ID = int(os.getenv("DEV_USER_ID", "0") or 0)  # только для локальной отладки без Telegram

CRISIS = re.compile(r"суицид|самоуб|покончить с соб|не хочу жить|убить себя|умереть хочу|хочу умереть|"
                    r"нет смысла жить|өзімді өлтір|өмір сүргім келмейді", re.I)

CHECKLIST_TEMPLATES = {
    "review": ("👁", "К просмотру / защите", [
        "Макет — проверить целостность, упаковать", "Планшеты / подрамники", "Флешка с исходниками + копия в облаке",
        "Пояснительная записка", "Тезисы доклада", "Сменная обувь", "Документы и зачётка",
        "Скотч, кнопки, булавки для развески", "Зарядка для ноутбука", "Вода и перекус"]),
    "painting": ("🎨", "Живопись", [
        "Гуашь / акварель", "Кисти: плоские и круглые", "Палитра", "Баночка для воды", "Бумага / ватман",
        "Планшет", "Малярный скотч", "Тряпка, салфетки", "Карандаш и ластик"]),
    "drawing": ("✏️", "Рисунок", [
        "Карандаши H–8B", "Ластик и клячка", "Нож для заточки", "Бумага А2 / А1", "Планшет",
        "Кнопки или скотч", "Растушёвка"]),
    "model": ("🧱", "Макетирование", [
        "Макетный нож + запасные лезвия", "Металлическая линейка", "Режущий коврик", "Клей ПВА и «Момент-кристалл»",
        "Картон / пенокартон", "Пинцет", "Карандаш и угольник"]),
    "drafting": ("📐", "Черчение и графика", [
        "Рейсшина / линейки", "Карандаши H, HB", "Линеры / рапидографы", "Циркуль", "Угольники, транспортир",
        "Ватман", "Ластик", "Малярный скотч"]),
    "digital": ("💻", "Компьютерные пары", [
        "Ноутбук и зарядка", "Мышь", "Флешка", "Наушники", "Файлы проекта синхронизированы в облаке"]),
}


# ---------- помощники ----------

def err(status: int, message: str):
    raise HTTPException(status_code=status, detail=message)


async def body(request: Request) -> dict:
    if not await request.body():
        return {}
    try:
        data = await request.json()
    except Exception:
        err(400, "Некорректный JSON")
    if not isinstance(data, dict):
        err(400, "Ожидался объект")
    return data


def current_user(request: Request):
    init_data = request.headers.get("X-Init-Data", "")
    tg_user = verify_init_data(init_data, BOT_TOKEN)
    if tg_user and ALLOWED_USER_IDS and tg_user["id"] not in ALLOWED_USER_IDS:
        err(403, "Это личное приложение")
    if tg_user:
        name = " ".join(x for x in (tg_user.get("first_name"), tg_user.get("last_name")) if x)
        existing = db.get_user(tg_user["id"])
        return existing or db.ensure_user(tg_user["id"], tg_user["id"], name)
    if DEV_USER_ID and not init_data:
        return db.get_user(DEV_USER_ID) or db.ensure_user(DEV_USER_ID, DEV_USER_ID, "Dev")
    err(401, "Открой приложение из Telegram")


def today(user) -> str:
    return datetime.now(tz_of(user)).date().isoformat()


def text_field(data: dict, key: str, limit: int, required: bool = False) -> str | None:
    v = data.get(key)
    v = v.strip() if isinstance(v, str) else None
    if required and not v:
        err(400, "Заполни поле")
    return v[:limit] if v else None


def int_field(data: dict, key: str, lo: int, hi: int, default=None):
    v = data.get(key, default)
    if v is None:
        return default
    try:
        v = int(v)
    except (TypeError, ValueError):
        err(400, f"Поле {key} должно быть числом")
    return max(lo, min(hi, v))


def dl_json(user, d) -> dict:
    st = db.subtasks(d["id"])
    return {
        "id": d["id"], "title": d["title"], "kind": d["kind"], "emoji": kind_emoji(d["kind"]),
        "kind_name": kind_name(d["kind"]), "subject_id": d["subject_id"], "subject": d["subject_name"],
        "due": d["due_at"], "status": d["status"], "done_at": d["done_at"], "priority": d["priority"],
        "notes": d["notes"],
        "stages": [{"id": s["id"], "title": s["title"], "due": s["due_at"], "done": bool(s["done"])} for s in st],
        "stages_done": sum(1 for s in st if s["done"]), "stages_total": len(st),
    }


def subject_json(user, s) -> dict:
    w = user["exam_weight"] or 40
    rd = grading.admission(s["rk1"], s["rk2"])
    fin = grading.final_score(s["rk1"], s["rk2"], s["exam"], w)
    out = {"id": s["id"], "name": s["name"], "teacher": s["teacher"], "credits": s["credits"],
           "rk1": s["rk1"], "rk2": s["rk2"], "exam": s["exam"], "notes": s["notes"],
           "admission": rd, "final": None, "letter": None, "gpa": None, "needed": [],
           "has_syllabus": bool(s["syllabus_file_id"]), "syllabus_name": s["syllabus_name"],
           "has_syllabus_text": bool(s["syllabus_text"]),
           "active": len(db.active_deadlines(user["id"], s["id"]))}
    if fin is not None:
        let, gp, trad = grading.letter(fin)
        out.update(final=grading.round_half_up(fin), letter=let, gpa=gp, trad=trad)
    elif rd is not None and rd >= 50:
        out["needed"] = [{"letter": let, "min": m, "need": need} for let, m, need in grading.needed_table(rd, w)]
    return out


def owned_deadline(user, did: int):
    d = db.deadline(user["id"], did)
    if not d:
        err(404, "Дедлайн не найден")
    return d


def respond(data=None, user=None, **extra):
    payload = {"ok": True, **(data or {}), **extra}
    if user is not None:
        new = rewards.check_achievements(user["id"])
        if new:
            payload["unlocked"] = new
        payload["coins"] = rewards.balance(user["id"])
    return JSONResponse(payload)


# ---------- общее ----------

async def bootstrap(request: Request):
    user = current_user(request)
    uid = user["id"]
    now = db.now()
    loc = datetime.now(tz_of(user))
    ss = sem_start(user)
    week = dates.week_number(loc.date(), ss)
    active = db.active_deadlines(uid)
    upcoming = [d for d in active if d["due_at"] >= now]
    end_today = int(datetime.combine(loc.date() + timedelta(days=1), datetime.min.time(), tzinfo=loc.tzinfo).timestamp())
    from ..views import classes_for
    classes_today = [{"subject": c["subject_name"], "start": c["start_t"], "end": c["end_t"], "room": c["room"]}
                     for c in classes_for(user, loc.date())]
    ci = db.q1("SELECT * FROM checkins WHERE user_id=? AND day=?", (uid, today(user)))
    return respond({
        "user": {"id": uid, "name": (user["name"] or "").split(" ")[0], "tz": user["tz"],
                 "theme": user["theme"] or "auto", "accent": user["accent"] or "blue",
                 "sem_start": user["sem_start"], "exam_weight": user["exam_weight"],
                 "zombie_until": user["zombie_until"] if (user["zombie_until"] or 0) > now else None},
        "today": today(user), "week": week if week and week > 0 else None,
        "parity": None if not week or week < 1 else ("числитель" if week % 2 else "знаменатель"),
        "next": dl_json(user, upcoming[0]) if upcoming else None,
        "upcoming": [dl_json(user, d) for d in upcoming[1:4]],
        "counts": {"active": len(active), "overdue": len(active) - len(upcoming),
                   "today": sum(1 for d in upcoming if d["due_at"] < end_today)},
        "classes_today": classes_today,
        "checkin": dict(ci) if ci else None,
        "pet": rewards.pet_state(uid),
        "ai": ai.ai_configured(),
        "kinds": [{"code": k, "emoji": e, "name": n} for k, (e, n) in KINDS.items()],
        "subjects": [{"id": s["id"], "name": s["name"]} for s in db.subjects(uid)],
    }, user=user)


# ---------- дедлайны и этапы ----------

async def deadlines_list(request: Request):
    user = current_user(request)
    status = request.query_params.get("status", "active")
    rows = db.done_deadlines(user["id"], 50) if status == "done" else db.active_deadlines(user["id"])
    return respond({"items": [dl_json(user, d) for d in rows]})


async def deadline_get(request: Request):
    user = current_user(request)
    return respond({"item": dl_json(user, owned_deadline(user, int(request.path_params["id"])))})


async def deadline_create(request: Request):
    user = current_user(request)
    data = await body(request)
    title = text_field(data, "title", 200, required=True)
    kind = data.get("kind") if data.get("kind") in KINDS else "other"
    due = int_field(data, "due", 0, 4_102_444_800)
    if not due:
        err(400, "Укажи срок")
    sid = data.get("subject_id")
    if sid and not db.subject(user["id"], int(sid)):
        sid = None
    did = db.add_deadline(user["id"], title, due, kind, int(sid) if sid else None,
                          int_field(data, "priority", 1, 3, 2), text_field(data, "notes", 1500))
    d = db.deadline(user["id"], did)
    if data.get("stages") and kind in ("project", "submit", "model", "drawings", "render", "sro", "review"):
        create_template(user, d)
    return respond({"item": dl_json(user, d)}, user=user)


async def deadline_update(request: Request):
    user = current_user(request)
    d = owned_deadline(user, int(request.path_params["id"]))
    data = await body(request)
    uid, did = user["id"], d["id"]
    gained = 0
    if "title" in data:
        db.update_deadline(uid, did, title=text_field(data, "title", 200, required=True))
    if "notes" in data:
        db.update_deadline(uid, did, notes=text_field(data, "notes", 1500))
    if "priority" in data:
        db.update_deadline(uid, did, priority=int_field(data, "priority", 1, 3, 2))
    if "kind" in data and data["kind"] in KINDS:
        db.update_deadline(uid, did, kind=data["kind"])
    if "subject_id" in data:
        sid = data["subject_id"]
        db.update_deadline(uid, did, subject_id=int(sid) if sid and db.subject(uid, int(sid)) else None)
    if "due" in data:
        db.reschedule_deadline(uid, did, int_field(data, "due", 0, 4_102_444_800))
    if data.get("status") == "done" and d["status"] != "done":
        db.update_deadline(uid, did, status="done", done_at=db.now(), snooze_at=None)
        gained = rewards.on_deadline_done(uid, d)
    elif data.get("status") == "todo" and d["status"] == "done":
        db.update_deadline(uid, did, status="todo", done_at=None)
    return respond({"item": dl_json(user, db.deadline(uid, did)), "gained": gained}, user=user)


async def deadline_delete(request: Request):
    user = current_user(request)
    d = owned_deadline(user, int(request.path_params["id"]))
    db.delete_deadline(user["id"], d["id"])
    return respond()


async def deadline_template(request: Request):
    user = current_user(request)
    d = owned_deadline(user, int(request.path_params["id"]))
    if not db.subtasks(d["id"]):
        create_template(user, d)
    return respond({"item": dl_json(user, db.deadline(user["id"], d["id"]))})


async def stage_create(request: Request):
    user = current_user(request)
    d = owned_deadline(user, int(request.path_params["id"]))
    data = await body(request)
    due = int_field(data, "due", 0, 4_102_444_800)
    db.add_subtask(d["id"], text_field(data, "title", 150, required=True), min(due, d["due_at"]) if due else None)
    return respond({"item": dl_json(user, db.deadline(user["id"], d["id"]))})


async def stage_update(request: Request):
    user = current_user(request)
    s = db.subtask_owned(user["id"], int(request.path_params["id"]))
    if not s:
        err(404, "Этап не найден")
    data = await body(request)
    gained = 0
    if "done" in data:
        done = 1 if data["done"] else 0
        db.ex("UPDATE subtasks SET done=? WHERE id=?", (done, s["id"]))
        if done:
            gained = rewards.award(user["id"], "stage", s["id"])
    if "title" in data:
        db.ex("UPDATE subtasks SET title=? WHERE id=?", (text_field(data, "title", 150, required=True), s["id"]))
    return respond({"item": dl_json(user, db.deadline(user["id"], s["deadline_id"])), "gained": gained}, user=user)


async def stage_delete(request: Request):
    user = current_user(request)
    s = db.subtask_owned(user["id"], int(request.path_params["id"]))
    if not s:
        err(404, "Этап не найден")
    db.ex("DELETE FROM subtasks WHERE id=?", (s["id"],))
    return respond({"item": dl_json(user, db.deadline(user["id"], s["deadline_id"]))})


# ---------- предметы, силлабус, расписание ----------

async def subjects_list(request: Request):
    user = current_user(request)
    items = [subject_json(user, s) for s in db.subjects(user["id"])]
    finals = [(s["final"], s["credits"]) for s in items if s["final"] is not None]
    g = grading.gpa(finals)
    return respond({"items": items, "gpa": round(g, 2) if g is not None else None,
                    "exam_weight": user["exam_weight"] or 40})


async def subject_get(request: Request):
    user = current_user(request)
    s = db.subject(user["id"], int(request.path_params["id"]))
    if not s:
        err(404, "Предмет не найден")
    out = subject_json(user, s)
    text = s["syllabus_text"] or ""
    out["syllabus_text"] = text[:60000]
    loc = datetime.now(tz_of(user))
    out["checkpoints"] = [
        {"title": c.title, "kind": c.kind, "emoji": kind_emoji(c.kind), "week": c.week,
         "due": int(c.due.timestamp()) if c.due else None}
        for c in syllabus.find_candidates(text, loc, sem_start(user))] if text else []
    out["criteria"] = _criteria(text)
    out["deadlines"] = [dl_json(user, d) for d in db.active_deadlines(user["id"], s["id"])]
    return respond({"item": out})


def _criteria(text: str) -> list[str]:
    """Строки силлабуса про оценивание и требования — чтобы быстро найти главное."""
    rx = re.compile(r"критери|оценив|баллов|требован|политик|пропуск|опоздан|штраф|бағала|талап", re.I)
    out = []
    for line in text.splitlines():
        line = line.strip()
        if 15 < len(line) < 400 and rx.search(line) and line not in out:
            out.append(line)
    return out[:25]


async def subject_update(request: Request):
    user = current_user(request)
    s = db.subject(user["id"], int(request.path_params["id"]))
    if not s:
        err(404, "Предмет не найден")
    data = await body(request)
    fields = {}
    for key in ("rk1", "rk2", "exam"):
        if key in data:
            v = data[key]
            if v in (None, ""):
                fields[key] = None
            else:
                try:
                    fields[key] = max(0.0, min(100.0, float(v)))
                except (TypeError, ValueError):
                    err(400, "Баллы — число от 0 до 100")
    if "credits" in data:
        fields["credits"] = int_field(data, "credits", 1, 30, 5)
    for key, lim in (("name", 120), ("teacher", 120), ("notes", 1500)):
        if key in data:
            fields[key] = text_field(data, key, lim, required=(key == "name"))
    if fields:
        db.update_subject(user["id"], s["id"], **fields)
    return respond({"item": subject_json(user, db.subject(user["id"], s["id"]))})


async def subject_send_syllabus(request: Request):
    user = current_user(request)
    s = db.subject(user["id"], int(request.path_params["id"]))
    if not s or not s["syllabus_file_id"]:
        err(404, "Силлабус не загружен — пришли файл боту в чат")
    tg = request.app.state.tg_app
    if tg is None:
        err(503, "Бот не запущен")
    await tg.bot.send_document(user["chat_id"], s["syllabus_file_id"], caption=f"📄 {s['name']}")
    return respond()


async def schedule(request: Request):
    user = current_user(request)
    loc = datetime.now(tz_of(user))
    week = dates.week_number(loc.date(), sem_start(user))
    return respond({
        "week": week if week and week > 0 else None, "today_wd": loc.weekday(),
        "parity_now": None if not week or week < 1 else (1 if week % 2 else 2),
        "classes": [{"id": c["id"], "subject": c["subject_name"], "weekday": c["weekday"], "start": c["start_t"],
                     "end": c["end_t"], "room": c["room"], "parity": c["parity"]} for c in db.classes(user["id"])],
    })


# ---------- чек-листы ----------

def _checklist_json(c) -> dict:
    items = db.q("SELECT * FROM checklist_items WHERE checklist_id=? ORDER BY pos, id", (c["id"],))
    return {"id": c["id"], "title": c["title"], "icon": c["icon"],
            "items": [{"id": i["id"], "text": i["text"], "checked": bool(i["checked"])} for i in items]}


def _owned_checklist(user, cid: int):
    c = db.q1("SELECT * FROM checklists WHERE id=? AND user_id=?", (cid, user["id"]))
    if not c:
        err(404, "Список не найден")
    return c


async def checklists(request: Request):
    user = current_user(request)
    rows = db.q("SELECT * FROM checklists WHERE user_id=? ORDER BY id", (user["id"],))
    return respond({"items": [_checklist_json(c) for c in rows],
                    "templates": [{"key": k, "icon": i, "title": t} for k, (i, t, _) in CHECKLIST_TEMPLATES.items()]})


async def checklist_create(request: Request):
    user = current_user(request)
    data = await body(request)
    tpl = CHECKLIST_TEMPLATES.get(data.get("template") or "")
    if tpl:
        icon, title, items = tpl
    else:
        icon, title, items = data.get("icon") or "🗒", text_field(data, "title", 80, required=True), []
    cid = db.ex("INSERT INTO checklists(user_id, title, icon, created_at) VALUES (?,?,?,?)",
                (user["id"], title, str(icon)[:4], db.now()))
    for i, text in enumerate(items):
        db.ex("INSERT INTO checklist_items(checklist_id, text, pos) VALUES (?,?,?)", (cid, text, i))
    return respond({"item": _checklist_json(db.q1("SELECT * FROM checklists WHERE id=?", (cid,)))})


async def checklist_action(request: Request):
    user = current_user(request)
    c = _owned_checklist(user, int(request.path_params["id"]))
    action = request.path_params["action"]
    if action == "delete":
        db.ex("DELETE FROM checklists WHERE id=?", (c["id"],))
        return respond()
    if action == "reset":
        db.ex("UPDATE checklist_items SET checked=0 WHERE checklist_id=?", (c["id"],))
    elif action == "add":
        data = await body(request)
        pos = db.q1("SELECT COALESCE(MAX(pos),0)+1 FROM checklist_items WHERE checklist_id=?", (c["id"],))[0]
        db.ex("INSERT INTO checklist_items(checklist_id, text, pos) VALUES (?,?,?)",
              (c["id"], text_field(data, "text", 150, required=True), pos))
    else:
        err(404, "Неизвестное действие")
    return respond({"item": _checklist_json(c)})


async def checklist_item(request: Request):
    user = current_user(request)
    item = db.q1("SELECT i.* FROM checklist_items i JOIN checklists c ON c.id=i.checklist_id "
                 "WHERE i.id=? AND c.user_id=?", (int(request.path_params["id"]), user["id"]))
    if not item:
        err(404, "Пункт не найден")
    if request.method == "DELETE":
        db.ex("DELETE FROM checklist_items WHERE id=?", (item["id"],))
    else:
        data = await body(request)
        db.ex("UPDATE checklist_items SET checked=? WHERE id=?", (1 if data.get("checked") else 0, item["id"]))
    c = db.q1("SELECT * FROM checklists WHERE id=?", (item["checklist_id"],))
    return respond({"item": _checklist_json(c)})


# ---------- дневник и чекины ----------

async def journal_list(request: Request):
    user = current_user(request)
    rows = db.q("SELECT * FROM journal WHERE user_id=? ORDER BY day DESC, id DESC LIMIT 100", (user["id"],))
    return respond({"items": [{"id": r["id"], "day": r["day"], "mood": r["mood"], "text": r["text"],
                               "tags": [t for t in (r["tags"] or "").split(",") if t],
                               "at": r["created_at"]} for r in rows]})


async def journal_create(request: Request):
    user = current_user(request)
    data = await body(request)
    text = text_field(data, "text", 4000, required=True)
    tags = data.get("tags") if isinstance(data.get("tags"), list) else []
    tags = ",".join(str(t)[:24].replace(",", " ") for t in tags[:6])
    day = today(user)
    db.ex("INSERT INTO journal(user_id, day, mood, tags, text, created_at) VALUES (?,?,?,?,?,?)",
          (user["id"], day, int_field(data, "mood", 1, 5), tags, text, db.now()))
    gained = rewards.award(user["id"], "journal", day)
    return respond({"gained": gained, "support": bool(CRISIS.search(text))}, user=user)


async def journal_delete(request: Request):
    user = current_user(request)
    db.ex("DELETE FROM journal WHERE id=? AND user_id=?", (int(request.path_params["id"]), user["id"]))
    return respond()


async def checkins_list(request: Request):
    user = current_user(request)
    since = (datetime.now(tz_of(user)).date() - timedelta(days=13)).isoformat()
    rows = db.q("SELECT * FROM checkins WHERE user_id=? AND day>=? ORDER BY day", (user["id"], since))
    return respond({"items": [dict(r) for r in rows], "streak": rewards.checkin_streak(user["id"])})


async def checkin_save(request: Request):
    user = current_user(request)
    data = await body(request)
    day = today(user)
    existing = db.q1("SELECT * FROM checkins WHERE user_id=? AND day=?", (user["id"], day))
    sleep = data.get("sleep")
    try:
        sleep = None if sleep is None else max(0.0, min(16.0, float(sleep)))
    except (TypeError, ValueError):
        err(400, "Сон — число часов")
    values = {"stress": int_field(data, "stress", 1, 5), "sleep": sleep, "energy": int_field(data, "energy", 1, 5),
              "meals": int_field(data, "meals", 0, 6), "note": text_field(data, "note", 500)}
    if existing:
        cols = ", ".join(f"{k}=?" for k in values)
        db.ex(f"UPDATE checkins SET {cols} WHERE user_id=? AND day=?", (*values.values(), user["id"], day))
    else:
        db.ex("INSERT INTO checkins(user_id, day, stress, sleep, energy, meals, note, created_at) "
              "VALUES (?,?,?,?,?,?,?,?)", (user["id"], day, *values.values(), db.now()))
    gained = rewards.award(user["id"], "checkin", day)
    tips = []
    if values["stress"] and values["stress"] >= 4:
        tips.append("breath")
    if sleep is not None and sleep < 6:
        tips.append("sleep")
    if values["energy"] and values["energy"] <= 2:
        tips.append("rest")
    if values["meals"] is not None and values["meals"] <= 1:
        tips.append("food")
    support = (values["stress"] == 5 and (values["energy"] or 5) <= 2) or bool(CRISIS.search(values["note"] or ""))
    return respond({"gained": gained, "tips": tips, "support": support}, user=user)


async def water(request: Request):
    user = current_user(request)
    data = await body(request)
    delta = 1 if int_field(data, "delta", -1, 1, 1) >= 0 else -1
    day = today(user)
    if not db.q1("SELECT 1 FROM checkins WHERE user_id=? AND day=?", (user["id"], day)):
        db.ex("INSERT INTO checkins(user_id, day, water, created_at) VALUES (?,?,0,?)", (user["id"], day, db.now()))
    db.ex("UPDATE checkins SET water=MAX(0, MIN(20, COALESCE(water,0)+?)) WHERE user_id=? AND day=?",
          (delta, user["id"], day))
    w = db.q1("SELECT water FROM checkins WHERE user_id=? AND day=?", (user["id"], day))["water"]
    return respond({"water": w}, user=user)


# ---------- стена поддержки ----------

async def wall_list(request: Request):
    user = current_user(request)
    uid = user["id"]
    posts = db.q("SELECT * FROM wall_posts WHERE reports < 3 ORDER BY id DESC LIMIT 60")
    out = []
    for p in posts:
        replies = db.q("SELECT * FROM wall_replies WHERE post_id=? ORDER BY id LIMIT 30", (p["id"],))
        marks = {r["kind"] for r in db.q("SELECT kind FROM wall_marks WHERE post_id=? AND user_id=?", (p["id"], uid))}
        out.append({"id": p["id"], "text": p["text"], "mood": p["mood"], "hugs": p["hugs"], "at": p["created_at"],
                    "mine": p["user_id"] == uid, "hugged": "hug" in marks, "reported": "report" in marks,
                    "replies": [{"id": r["id"], "text": r["text"], "at": r["created_at"],
                                 "mine": r["user_id"] == uid} for r in replies]})
    return respond({"items": out})


def _daily_count(sql: str, uid: int) -> int:
    return db.q1(sql, (uid, db.now() - 86400))[0]


async def wall_create(request: Request):
    user = current_user(request)
    data = await body(request)
    text = text_field(data, "text", 600, required=True)
    if _daily_count("SELECT COUNT(*) FROM wall_posts WHERE user_id=? AND created_at>?", user["id"]) >= 5:
        err(429, "Не больше 5 записей в сутки")
    mood = data.get("mood") if data.get("mood") in ("tired", "anxious", "sad", "angry", "ok", "proud") else None
    db.ex("INSERT INTO wall_posts(user_id, text, mood, created_at) VALUES (?,?,?,?)",
          (user["id"], text, mood, db.now()))
    return respond({"support": bool(CRISIS.search(text))})


async def wall_action(request: Request):
    user = current_user(request)
    uid = user["id"]
    p = db.q1("SELECT * FROM wall_posts WHERE id=?", (int(request.path_params["id"]),))
    if not p:
        err(404, "Запись не найдена")
    action = request.path_params["action"]
    gained = 0
    if action == "hug":
        cur = db.conn().execute("INSERT OR IGNORE INTO wall_marks(post_id, user_id, kind) VALUES (?,?,'hug')",
                                (p["id"], uid))
        if cur.rowcount:
            db.ex("UPDATE wall_posts SET hugs=hugs+1 WHERE id=?", (p["id"],))
            if p["user_id"] != uid:
                rewards.log_event(uid, "support")
                gained = rewards.award_daily(uid, "support", today(user), 5)
        db.conn().commit()
    elif action == "reply":
        data = await body(request)
        text = text_field(data, "text", 300, required=True)
        if _daily_count("SELECT COUNT(*) FROM wall_replies WHERE user_id=? AND created_at>?", uid) >= 30:
            err(429, "Слишком много ответов за сутки")
        db.ex("INSERT INTO wall_replies(post_id, user_id, text, created_at) VALUES (?,?,?,?)",
              (p["id"], uid, text, db.now()))
        if p["user_id"] != uid:
            rewards.log_event(uid, "support")
            gained = rewards.award_daily(uid, "support", today(user), 5)
    elif action == "report":
        cur = db.conn().execute("INSERT OR IGNORE INTO wall_marks(post_id, user_id, kind) VALUES (?,?,'report')",
                                (p["id"], uid))
        if cur.rowcount:
            db.ex("UPDATE wall_posts SET reports=reports+1 WHERE id=?", (p["id"],))
        db.conn().commit()
    elif action == "delete":
        if p["user_id"] != uid:
            err(403, "Можно удалить только свою запись")
        db.ex("DELETE FROM wall_posts WHERE id=?", (p["id"],))
    else:
        err(404, "Неизвестное действие")
    return respond({"gained": gained}, user=user)


async def reply_delete(request: Request):
    user = current_user(request)
    db.ex("DELETE FROM wall_replies WHERE id=? AND user_id=?", (int(request.path_params["id"]), user["id"]))
    return respond()


# ---------- активности, режим зомби ----------

async def activity(request: Request):
    user = current_user(request)
    data = await body(request)
    kind = data.get("kind")
    if kind not in ("breath", "warmup"):
        err(400, "Неизвестная активность")
    rewards.log_event(user["id"], kind)
    gained = rewards.award_daily(user["id"], kind, today(user), 3)
    return respond({"gained": gained}, user=user)


async def zombie(request: Request):
    user = current_user(request)
    data = await body(request)
    if data.get("on"):
        hours = int_field(data, "hours", 1, 10, 4)
        until = db.now() + hours * 3600
        db.set_user(user["id"], zombie_until=until, zombie_last=db.now())
        rewards.log_event(user["id"], "zombie")
    else:
        until = None
        db.set_user(user["id"], zombie_until=None)
    return respond({"zombie_until": until}, user=user)


# ---------- питомец ----------

async def pet(request: Request):
    user = current_user(request)
    return respond({"pet": rewards.pet_state(user["id"]), "shop": rewards.shop_list(),
                    "foods": rewards.foods_list(), "species": list(rewards.SPECIES),
                    "game_cap": rewards.GAME_DAILY_CAP,
                    "achievements": rewards.achievements_list(user["id"]),
                    "history": rewards.history(user["id"])}, user=user)


async def pet_action(request: Request):
    user = current_user(request)
    data = await body(request)
    action = request.path_params["action"]
    uid = user["id"]
    extra = {}
    if action == "rename":
        name = text_field(data, "name", 20, required=True)
        fields = {"name": name}
        if data.get("color") in rewards.COLORS:
            fields["color"] = data["color"]
        if data.get("species") in rewards.SPECIES:
            fields["species"] = data["species"]
        rewards.pet_state(uid)
        cols = ", ".join(f"{k}=?" for k in fields)
        db.ex(f"UPDATE pets SET {cols} WHERE user_id=?", (*fields.values(), uid))
        ok, msg = True, "Сохранено"
    elif action == "feed":
        food = data.get("food")
        if food:
            ok, msg, reaction = rewards.feed(uid, str(food))
            extra["reaction"] = reaction
        else:
            ok, msg = rewards.pet_action(uid, "feed")
    elif action == "game":
        coins, msg = rewards.game_reward(uid, str(data.get("game")), int_field(data, "score", 0, 500, 0), today(user))
        ok = True
        extra["earned"] = coins
    elif action == "buy":
        ok, msg = rewards.buy(uid, str(data.get("item")))
    elif action == "equip":
        ok, msg = rewards.equip(uid, str(data.get("item")), bool(data.get("on")))
    else:
        ok, msg = rewards.pet_action(uid, action)
    if not ok:
        err(400, msg)
    return respond({"pet": rewards.pet_state(uid), "message": msg, **extra}, user=user)


THEMES = ("auto", "dark", "light", "midnight", "graphite", "paper", "forest")
ACCENTS = ("blue", "orange", "mint", "violet", "pink", "yellow", "red", "teal")


async def settings(request: Request):
    user = current_user(request)
    data = await body(request)
    fields = {}
    if data.get("theme") in THEMES:
        fields["theme"] = data["theme"]
    if data.get("accent") in ACCENTS:
        fields["accent"] = data["accent"]
    if fields:
        db.set_user(user["id"], **fields)
    return respond(fields)


# ---------- ИИ ----------

async def ai_endpoint(request: Request):
    user = current_user(request)
    if request.path_params["mode"] not in ("review", "defense"):
        err(404, "Неизвестный режим")
    data = await body(request)
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    images = data.get("images")
    try:
        if request.path_params["mode"] == "review":
            text = await ai.review(user["id"], project, images)
        else:
            history = data.get("messages") if isinstance(data.get("messages"), list) else []
            text = await ai.defense(user["id"], project, history, images)
    except ai.AIError as e:
        err(400, str(e))
    return respond({"text": text, "ai": ai.ai_configured()})


# ---------- приложение ----------

async def index(request: Request):
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


async def health(request: Request):
    """Для проверки хостингом и «будильника», чтобы бесплатный сервис не засыпал."""
    return PlainTextResponse("ok", headers={"Cache-Control": "no-store"})


async def http_error(request: Request, exc: HTTPException):
    return JSONResponse({"ok": False, "error": exc.detail}, status_code=exc.status_code)


async def server_error(request: Request, exc: Exception):
    log.exception("API error", exc_info=exc)
    return JSONResponse({"ok": False, "error": "Ошибка сервера, попробуй ещё раз"}, status_code=500)


class RevalidatedStatic(StaticFiles):
    """Браузер (и WebView Telegram) каждый раз сверяет ETag — после обновления бота сразу видна новая версия."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(tg_app=None) -> Starlette:
    routes = [
        Route("/", index),
        Route("/health", health, methods=["GET", "HEAD"]),
        Route("/api/bootstrap", bootstrap),
        Route("/api/deadlines", deadlines_list),
        Route("/api/deadlines", deadline_create, methods=["POST"]),
        Route("/api/deadlines/{id:int}", deadline_get),
        Route("/api/deadlines/{id:int}", deadline_update, methods=["PATCH"]),
        Route("/api/deadlines/{id:int}", deadline_delete, methods=["DELETE"]),
        Route("/api/deadlines/{id:int}/template", deadline_template, methods=["POST"]),
        Route("/api/deadlines/{id:int}/stages", stage_create, methods=["POST"]),
        Route("/api/stages/{id:int}", stage_update, methods=["PATCH"]),
        Route("/api/stages/{id:int}", stage_delete, methods=["DELETE"]),
        Route("/api/subjects", subjects_list),
        Route("/api/subjects/{id:int}", subject_get),
        Route("/api/subjects/{id:int}", subject_update, methods=["PATCH"]),
        Route("/api/subjects/{id:int}/send-syllabus", subject_send_syllabus, methods=["POST"]),
        Route("/api/schedule", schedule),
        Route("/api/checklists", checklists),
        Route("/api/checklists", checklist_create, methods=["POST"]),
        Route("/api/checklists/{id:int}/{action}", checklist_action, methods=["POST"]),
        Route("/api/checklist-items/{id:int}", checklist_item, methods=["PATCH", "DELETE"]),
        Route("/api/journal", journal_list),
        Route("/api/journal", journal_create, methods=["POST"]),
        Route("/api/journal/{id:int}", journal_delete, methods=["DELETE"]),
        Route("/api/checkins", checkins_list),
        Route("/api/checkins", checkin_save, methods=["POST"]),
        Route("/api/water", water, methods=["POST"]),
        Route("/api/wall", wall_list),
        Route("/api/wall", wall_create, methods=["POST"]),
        Route("/api/wall/{id:int}/{action}", wall_action, methods=["POST"]),
        Route("/api/wall-replies/{id:int}", reply_delete, methods=["DELETE"]),
        Route("/api/activity", activity, methods=["POST"]),
        Route("/api/zombie", zombie, methods=["POST"]),
        Route("/api/pet", pet),
        Route("/api/settings", settings, methods=["POST"]),
        Route("/api/pet/{action}", pet_action, methods=["POST"]),
        Route("/api/ai/{mode:str}", ai_endpoint, methods=["POST"]),
        Mount("/static", RevalidatedStatic(directory=STATIC), name="static"),
    ]
    app = Starlette(routes=routes, middleware=[Middleware(GZipMiddleware, minimum_size=1000)],
                    exception_handlers={HTTPException: http_error, Exception: server_error})
    app.state.tg_app = tg_app
    return app


async def serve(tg_app, host: str, port: int) -> None:
    """Запускает uvicorn внутри event loop бота."""
    import uvicorn

    class Server(uvicorn.Server):
        # сигналы обрабатывает бот, uvicorn их не перехватывает
        def install_signal_handlers(self) -> None:
            pass

        def capture_signals(self):
            return contextlib.nullcontext()

    config = uvicorn.Config(create_app(tg_app), host=host, port=port, log_level="warning", lifespan="off",
                            proxy_headers=True, forwarded_allow_ips="*")
    await Server(config).serve()

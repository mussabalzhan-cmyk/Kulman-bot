"""Хранилище на SQLite. Все времена хранятся как unix-timestamp (UTC)."""
import sqlite3
import time
from pathlib import Path

from .config import DB_PATH, DEFAULT_TZ

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id           INTEGER PRIMARY KEY,
    chat_id      INTEGER NOT NULL,
    name         TEXT,
    tz           TEXT    DEFAULT 'Asia/Almaty',
    morning      TEXT    DEFAULT '08:00',
    digest_on    INTEGER DEFAULT 1,
    weekly_on    INTEGER DEFAULT 1,
    offsets      TEXT    DEFAULT '10080,4320,1440,180',
    sem_start    TEXT,
    exam_weight  INTEGER DEFAULT 40,
    last_digest  TEXT,
    last_weekly  TEXT,
    created_at   INTEGER
);
CREATE TABLE IF NOT EXISTS subjects (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name             TEXT    NOT NULL,
    teacher          TEXT,
    credits          INTEGER DEFAULT 5,
    rk1              REAL,
    rk2              REAL,
    exam             REAL,
    syllabus_file_id TEXT,
    syllabus_name    TEXT,
    notes            TEXT,
    created_at       INTEGER
);
CREATE TABLE IF NOT EXISTS deadlines (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    subject_id   INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
    title        TEXT    NOT NULL,
    kind         TEXT    DEFAULT 'other',
    due_at       INTEGER NOT NULL,
    priority     INTEGER DEFAULT 2,
    status       TEXT    DEFAULT 'todo',
    done_at      INTEGER,
    notes        TEXT,
    remind_base  INTEGER,
    overdue_sent INTEGER DEFAULT 0,
    snooze_at    INTEGER,
    created_at   INTEGER
);
CREATE TABLE IF NOT EXISTS subtasks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    deadline_id INTEGER NOT NULL REFERENCES deadlines(id) ON DELETE CASCADE,
    title       TEXT    NOT NULL,
    due_at      INTEGER,
    done        INTEGER DEFAULT 0,
    pos         INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS reminders_sent (
    deadline_id INTEGER NOT NULL REFERENCES deadlines(id) ON DELETE CASCADE,
    offset_min  INTEGER NOT NULL,
    PRIMARY KEY (deadline_id, offset_min)
);
CREATE TABLE IF NOT EXISTS classes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    subject_id INTEGER REFERENCES subjects(id) ON DELETE CASCADE,
    weekday    INTEGER NOT NULL,
    start_t    TEXT    NOT NULL,
    end_t      TEXT,
    room       TEXT,
    parity     INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_deadlines_user ON deadlines(user_id, status, due_at);
CREATE INDEX IF NOT EXISTS idx_subjects_user ON subjects(user_id);
CREATE INDEX IF NOT EXISTS idx_classes_user ON classes(user_id, weekday);

-- ===== Mini App: забота о себе, чек-листы, питомец =====
CREATE TABLE IF NOT EXISTS journal (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day        TEXT    NOT NULL,
    mood       INTEGER,
    tags       TEXT,
    text       TEXT    NOT NULL,
    created_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_journal_user ON journal(user_id, day);
CREATE TABLE IF NOT EXISTS checkins (
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day        TEXT    NOT NULL,
    stress     INTEGER,
    sleep      REAL,
    energy     INTEGER,
    meals      INTEGER,
    water      INTEGER DEFAULT 0,
    note       TEXT,
    created_at INTEGER,
    PRIMARY KEY (user_id, day)
);
CREATE TABLE IF NOT EXISTS wall_posts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    text       TEXT    NOT NULL,
    mood       TEXT,
    hugs       INTEGER DEFAULT 0,
    reports    INTEGER DEFAULT 0,
    created_at INTEGER
);
CREATE TABLE IF NOT EXISTS wall_replies (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id    INTEGER NOT NULL REFERENCES wall_posts(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL,
    text       TEXT    NOT NULL,
    created_at INTEGER
);
CREATE TABLE IF NOT EXISTS wall_marks (
    post_id INTEGER NOT NULL REFERENCES wall_posts(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL,
    kind    TEXT    NOT NULL,          -- hug | report
    PRIMARY KEY (post_id, user_id, kind)
);
CREATE TABLE IF NOT EXISTS checklists (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title      TEXT    NOT NULL,
    icon       TEXT,
    created_at INTEGER
);
CREATE TABLE IF NOT EXISTS checklist_items (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    checklist_id INTEGER NOT NULL REFERENCES checklists(id) ON DELETE CASCADE,
    text         TEXT    NOT NULL,
    checked      INTEGER DEFAULT 0,
    pos          INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pets (
    user_id    INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    name       TEXT    DEFAULT 'Кубик',
    color      TEXT    DEFAULT 'sand',
    hunger     REAL    DEFAULT 80,
    joy        REAL    DEFAULT 80,
    energy     REAL    DEFAULT 80,
    equipped   TEXT    DEFAULT '',
    updated_at INTEGER
);
CREATE TABLE IF NOT EXISTS inventory (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    item    TEXT    NOT NULL,
    PRIMARY KEY (user_id, item)
);
CREATE TABLE IF NOT EXISTS points (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reason     TEXT    NOT NULL,
    ref        TEXT    NOT NULL,
    amount     INTEGER NOT NULL,
    created_at INTEGER,
    UNIQUE (user_id, reason, ref)
);
CREATE TABLE IF NOT EXISTS achievements (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    code        TEXT    NOT NULL,
    unlocked_at INTEGER,
    PRIMARY KEY (user_id, code)
);
CREATE TABLE IF NOT EXISTS events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind       TEXT    NOT NULL,
    created_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_events_user ON events(user_id, kind, created_at);
"""

# Новые столбцы для уже существующих баз (ALTER TABLE не поддерживает IF NOT EXISTS)
MIGRATIONS = [
    ("users", "zombie_until", "INTEGER"),
    ("users", "zombie_last", "INTEGER"),
    ("subjects", "syllabus_text", "TEXT"),
    ("users", "theme", "TEXT"),
    ("users", "accent", "TEXT"),
    ("pets", "species", "TEXT DEFAULT 'cube'"),
]

_conn: sqlite3.Connection | None = None


def _migrate(c: sqlite3.Connection) -> None:
    for table, column, decl in MIGRATIONS:
        cols = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            c.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        if DB_PATH != ":memory:":
            Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA foreign_keys = ON")
        _conn.execute("PRAGMA journal_mode = WAL")
        _conn.executescript(SCHEMA)
        _migrate(_conn)
        _conn.commit()
    return _conn


def q(sql: str, params=()) -> list[sqlite3.Row]:
    return conn().execute(sql, params).fetchall()


def q1(sql: str, params=()) -> sqlite3.Row | None:
    return conn().execute(sql, params).fetchone()


def ex(sql: str, params=()) -> int:
    cur = conn().execute(sql, params)
    conn().commit()
    return cur.lastrowid


def now() -> int:
    return int(time.time())


# ---------- пользователи ----------

def ensure_user(user_id: int, chat_id: int, name: str | None) -> sqlite3.Row:
    row = q1("SELECT * FROM users WHERE id=?", (user_id,))
    if row is None:
        ex(
            "INSERT INTO users(id, chat_id, name, tz, created_at) VALUES (?,?,?,?,?)",
            (user_id, chat_id, name, DEFAULT_TZ, now()),
        )
    elif row["chat_id"] != chat_id or row["name"] != name:
        ex("UPDATE users SET chat_id=?, name=? WHERE id=?", (chat_id, name, user_id))
    return q1("SELECT * FROM users WHERE id=?", (user_id,))


def get_user(user_id: int) -> sqlite3.Row | None:
    return q1("SELECT * FROM users WHERE id=?", (user_id,))


def set_user(user_id: int, **fields) -> None:
    cols = ", ".join(f"{k}=?" for k in fields)
    ex(f"UPDATE users SET {cols} WHERE id=?", (*fields.values(), user_id))


# ---------- предметы ----------

def subjects(user_id: int) -> list[sqlite3.Row]:
    return q("SELECT * FROM subjects WHERE user_id=? ORDER BY name COLLATE NOCASE", (user_id,))


def subject(user_id: int, subject_id: int) -> sqlite3.Row | None:
    return q1("SELECT * FROM subjects WHERE id=? AND user_id=?", (subject_id, user_id))


def add_subject(user_id: int, name: str, credits: int = 5, teacher: str | None = None) -> int:
    return ex(
        "INSERT INTO subjects(user_id, name, credits, teacher, created_at) VALUES (?,?,?,?,?)",
        (user_id, name.strip()[:120], credits, teacher, now()),
    )


def update_subject(user_id: int, subject_id: int, **fields) -> None:
    cols = ", ".join(f"{k}=?" for k in fields)
    ex(f"UPDATE subjects SET {cols} WHERE id=? AND user_id=?", (*fields.values(), subject_id, user_id))


def delete_subject(user_id: int, subject_id: int) -> None:
    ex("DELETE FROM subjects WHERE id=? AND user_id=?", (subject_id, user_id))


# ---------- дедлайны ----------

DL_SELECT = (
    "SELECT d.*, s.name AS subject_name FROM deadlines d "
    "LEFT JOIN subjects s ON s.id = d.subject_id "
)


def add_deadline(user_id: int, title: str, due_at: int, kind: str = "other",
                 subject_id: int | None = None, priority: int = 2, notes: str | None = None) -> int:
    t = now()
    return ex(
        "INSERT INTO deadlines(user_id, subject_id, title, kind, due_at, priority, notes, remind_base,"
        " overdue_sent, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (user_id, subject_id, title.strip()[:200], kind, due_at, priority, notes, t,
         1 if due_at <= t else 0, t),
    )


def deadline(user_id: int, deadline_id: int) -> sqlite3.Row | None:
    return q1(DL_SELECT + "WHERE d.id=? AND d.user_id=?", (deadline_id, user_id))


def active_deadlines(user_id: int, subject_id: int | None = None) -> list[sqlite3.Row]:
    if subject_id:
        return q(DL_SELECT + "WHERE d.user_id=? AND d.status='todo' AND d.subject_id=? ORDER BY d.due_at",
                 (user_id, subject_id))
    return q(DL_SELECT + "WHERE d.user_id=? AND d.status='todo' ORDER BY d.due_at", (user_id,))


def done_deadlines(user_id: int, limit: int = 25) -> list[sqlite3.Row]:
    return q(DL_SELECT + "WHERE d.user_id=? AND d.status='done' ORDER BY d.done_at DESC LIMIT ?",
             (user_id, limit))


def deadlines_between(user_id: int, start: int, end: int) -> list[sqlite3.Row]:
    return q(DL_SELECT + "WHERE d.user_id=? AND d.status='todo' AND d.due_at>=? AND d.due_at<? ORDER BY d.due_at",
             (user_id, start, end))


def update_deadline(user_id: int, deadline_id: int, **fields) -> None:
    cols = ", ".join(f"{k}=?" for k in fields)
    ex(f"UPDATE deadlines SET {cols} WHERE id=? AND user_id=?", (*fields.values(), deadline_id, user_id))


def reschedule_deadline(user_id: int, deadline_id: int, due_at: int) -> None:
    """Новый срок: напоминания начинают считаться заново."""
    update_deadline(user_id, deadline_id, due_at=due_at, remind_base=now(), overdue_sent=0,
                    snooze_at=None, status="todo", done_at=None)
    ex("DELETE FROM reminders_sent WHERE deadline_id=?", (deadline_id,))


def delete_deadline(user_id: int, deadline_id: int) -> None:
    ex("DELETE FROM deadlines WHERE id=? AND user_id=?", (deadline_id, user_id))


# ---------- этапы ----------

def subtasks(deadline_id: int) -> list[sqlite3.Row]:
    return q("SELECT * FROM subtasks WHERE deadline_id=? ORDER BY pos, id", (deadline_id,))


def add_subtask(deadline_id: int, title: str, due_at: int | None = None) -> int:
    pos = q1("SELECT COALESCE(MAX(pos), 0) + 1 AS p FROM subtasks WHERE deadline_id=?", (deadline_id,))["p"]
    return ex("INSERT INTO subtasks(deadline_id, title, due_at, pos) VALUES (?,?,?,?)",
              (deadline_id, title.strip()[:150], due_at, pos))


def subtask_owned(user_id: int, subtask_id: int) -> sqlite3.Row | None:
    return q1(
        "SELECT t.* FROM subtasks t JOIN deadlines d ON d.id=t.deadline_id WHERE t.id=? AND d.user_id=?",
        (subtask_id, user_id),
    )


def open_stages_until(user_id: int, until: int) -> list[sqlite3.Row]:
    return q(
        "SELECT t.*, d.title AS deadline_title, d.id AS did FROM subtasks t "
        "JOIN deadlines d ON d.id=t.deadline_id "
        "WHERE d.user_id=? AND d.status='todo' AND t.done=0 AND t.due_at IS NOT NULL AND t.due_at<? "
        "ORDER BY t.due_at",
        (user_id, until),
    )


# ---------- расписание ----------

def classes(user_id: int) -> list[sqlite3.Row]:
    return q(
        "SELECT c.*, s.name AS subject_name FROM classes c LEFT JOIN subjects s ON s.id=c.subject_id "
        "WHERE c.user_id=? ORDER BY c.weekday, c.start_t",
        (user_id,),
    )

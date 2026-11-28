"""Локальный просмотр Mini App в обычном браузере, без Telegram и без бота.

    python -m bot.webapp.dev          → http://127.0.0.1:8090

Использует отдельную базу data/dev.db с демо-данными и тестового пользователя DEV_USER_ID=1.
Не запускай это на сервере: здесь отключена проверка входа через Telegram.
"""
import os
import sys

# python -m bot.webapp.dev [порт] [путь к базе]
os.environ.setdefault("DB_PATH", sys.argv[2] if len(sys.argv) > 2 else os.path.join("data", "dev.db"))
os.environ["DEV_USER_ID"] = os.environ.get("DEV_USER_ID", "1")

from datetime import date, timedelta  # noqa: E402

from .. import db, rewards  # noqa: E402
from ..handlers.deadlines import create_template  # noqa: E402

UID = int(os.environ["DEV_USER_ID"])


def seed() -> None:
    if db.subjects(UID):
        return
    db.ensure_user(UID, UID, "Айжан")
    db.set_user(UID, sem_start=(date.today() - timedelta(weeks=12, days=date.today().weekday())).isoformat())
    arch = db.add_subject(UID, "Архитектурное проектирование", 8, "Сейткали А.Б.")
    hist = db.add_subject(UID, "История архитектуры", 5, "Ким Е.В.")
    paint = db.add_subject(UID, "Живопись", 5)
    db.update_subject(UID, arch, rk1=86, rk2=91, syllabus_text=(
        "Силлабус «Архитектурное проектирование 3»\n"
        "Неделя | Тема | Контроль\n3 | Анализ участка | Просмотр предпроектного анализа\n"
        "7 | Эскиз | РК1, кафедральный просмотр эскиза\n10 | Клаузура | Клаузура 4 часа\n"
        "15 | Подача | РК2, подача планшетов\n"
        "Критерии оценивания: концепция — 30 баллов, графика — 30 баллов, макет — 20 баллов, защита — 20 баллов.\n"
        "Требования к подаче: 2 планшета А1, макет 1:200, пояснительная записка.\n"
        "Политика курса: опоздание с подачей — минус 10 баллов за каждый день."))
    db.update_subject(UID, hist, rk1=78, rk2=74)
    db.update_subject(UID, paint, rk1=90, rk2=88, exam=93)
    now = db.now()
    p = db.add_deadline(UID, "Курсовой проект: детская библиотека", now + 9 * 86400 + 5 * 3600, "project", arch, 3)
    create_template(db.get_user(UID), db.deadline(UID, p))
    for i, s in enumerate(db.subtasks(p)[:3]):
        db.ex("UPDATE subtasks SET done=1 WHERE id=?", (s["id"],))
    db.add_deadline(UID, "Эскиз главного фасада", now + 20 * 3600, "sketch", arch)
    db.add_deadline(UID, "Реферат: модернизм в Алматы", now + 4 * 86400, "sro", hist)
    db.add_deadline(UID, "Натюрморт гуашью", now - 3 * 3600, "art", paint)
    wd = date.today().weekday()
    for start, end, subj, room in (("09:00", "10:50", arch, "305"), ("11:00", "12:50", hist, "212")):
        db.ex("INSERT INTO classes(user_id, subject_id, weekday, start_t, end_t, room, parity) VALUES (?,?,?,?,?,?,0)",
              (UID, subj, wd, start, end, room))
    db.ex("INSERT INTO classes(user_id, subject_id, weekday, start_t, end_t, room, parity) VALUES (?,?,?,?,?,?,0)",
          (UID, paint, (wd + 1) % 7, "13:00", "15:50", "мастерская 2"))
    for i, (st, sl, en) in enumerate([(3, 7, 3), (4, 5.5, 2), (2, 8, 4), (3, 6, 3), (4, 5, 2), (2, 7.5, 4)]):
        day = (date.today() - timedelta(days=6 - i)).isoformat()
        db.ex("INSERT INTO checkins(user_id, day, stress, sleep, energy, meals, water, created_at) VALUES (?,?,?,?,?,?,?,?)",
              (UID, day, st, sl, en, 3, 5, now))
    db.ex("INSERT INTO journal(user_id, day, mood, tags, text, created_at) VALUES (?,?,?,?,?,?)",
          (UID, (date.today() - timedelta(days=1)).isoformat(), 4, "просмотр,радость",
           "Руководитель одобрил концепцию! Сказал усилить связь с парком и показать схему входов.", now - 86400))
    db.ensure_user(2, 2, "Другой студент")
    db.ex("INSERT INTO wall_posts(user_id, text, mood, hugs, created_at) VALUES (?,?,?,?,?)",
          (2, "Третью ночь клею макет, руки уже не слушаются. Кажется, ничего не успею к просмотру…", "tired", 4, now - 7200))
    db.ex("INSERT INTO wall_replies(post_id, user_id, text, created_at) VALUES (1, 3, 'Обнимаю 🤍 Успеешь, мы все через это проходили', ?)",
          (now - 3600,))
    rewards.pet_state(UID)
    rewards.award(UID, "deadline", "demo", 60)


def main() -> None:
    import uvicorn

    from .server import create_app
    seed()
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8090
    print(f"Mini App (демо): http://127.0.0.1:{port}")
    uvicorn.run(create_app(None), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()

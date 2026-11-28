"""Баллы, достижения, питомец и магазин. Используется и ботом, и Mini App."""
import json
from datetime import date, datetime, timedelta

from . import db

# ---------- баллы ----------

REWARDS = {
    "deadline": 20,        # сдал работу
    "deadline_ontime": 10,  # бонус, если вовремя
    "stage": 5,            # закрыл этап
    "checkin": 5,          # ежедневный чекин
    "journal": 3,          # запись в дневнике (1 раз в день)
    "breath": 3,           # дыхательная практика (до 3 раз в день)
    "warmup": 3,           # разминка (до 3 раз в день)
    "support": 2,          # поддержал кого-то на стене (до 5 раз в день)
    "achievement": 15,
    "welcome": 30,
}


def award(user_id: int, reason: str, ref: str, amount: int | None = None) -> int:
    """Начисляет баллы один раз на (reason, ref). Возвращает начисленное (0 — уже было)."""
    amount = REWARDS.get(reason, 0) if amount is None else amount
    cur = db.conn().execute(
        "INSERT OR IGNORE INTO points(user_id, reason, ref, amount, created_at) VALUES (?,?,?,?,?)",
        (user_id, reason, str(ref), amount, db.now()))
    db.conn().commit()
    return amount if cur.rowcount else 0


def balance(user_id: int) -> int:
    return db.q1("SELECT COALESCE(SUM(amount), 0) AS b FROM points WHERE user_id=?", (user_id,))["b"]


def award_daily(user_id: int, reason: str, day: str, limit: int) -> int:
    """Для повторяемых действий: не больше `limit` начислений в день."""
    for i in range(limit):
        got = award(user_id, reason, f"{day}#{i}")
        if got:
            return got
    return 0


def log_event(user_id: int, kind: str) -> None:
    db.ex("INSERT INTO events(user_id, kind, created_at) VALUES (?,?,?)", (user_id, kind, db.now()))


def on_deadline_done(user_id: int, d) -> int:
    got = award(user_id, "deadline", d["id"])
    if got and d["due_at"] >= db.now():
        got += award(user_id, "deadline_ontime", d["id"])
    return got


# ---------- достижения ----------

ACHIEVEMENTS = [
    # код, иконка, название, описание
    ("first_done", "🎯", "Первая сдача", "Отметь первую работу сданной"),
    ("done_10", "🏆", "Десять подач", "Сдай 10 работ"),
    ("on_time_5", "⏱", "Пунктуальность", "Сдай 5 работ вовремя"),
    ("stages_all", "🧩", "По плану", "Закрой все этапы большого проекта"),
    ("checkin_1", "🌱", "Первый чекин", "Отметь своё состояние"),
    ("streak_7", "🔥", "Неделя заботы", "Чекин 7 дней подряд"),
    ("journal_1", "📓", "Дорогой дневник", "Первая запись в дневнике"),
    ("journal_10", "📚", "Летописец", "10 записей в дневнике"),
    ("breath_5", "🫁", "Дыши глубже", "5 дыхательных практик"),
    ("warmup_5", "🤸", "Размялся", "5 разминок"),
    ("water_8", "💧", "Водный баланс", "8 стаканов воды за день"),
    ("support_3", "🤍", "Плечо рядом", "Поддержи троих на стене"),
    ("zombie", "🧟", "Пережил ночь", "Включи режим зомби"),
    ("stylist", "🎩", "Стилист", "Надень питомцу аксессуар"),
    ("decorator", "🪴", "Обустройство", "Купи 3 вещи в студию"),
]
ACH_BY_CODE = {a[0]: a for a in ACHIEVEMENTS}


def _stats(uid: int) -> dict:
    one = lambda sql, p=(): db.q1(sql, p)[0]  # noqa: E731
    s = {
        "done": one("SELECT COUNT(*) FROM deadlines WHERE user_id=? AND status='done'", (uid,)),
        "on_time": one("SELECT COUNT(*) FROM deadlines WHERE user_id=? AND status='done' AND done_at<=due_at",
                       (uid,)),
        "checkins": one("SELECT COUNT(*) FROM checkins WHERE user_id=?", (uid,)),
        "journal": one("SELECT COUNT(*) FROM journal WHERE user_id=?", (uid,)),
        "breath": one("SELECT COUNT(*) FROM events WHERE user_id=? AND kind='breath'", (uid,)),
        "warmup": one("SELECT COUNT(*) FROM events WHERE user_id=? AND kind='warmup'", (uid,)),
        "zombie": one("SELECT COUNT(*) FROM events WHERE user_id=? AND kind='zombie'", (uid,)),
        "support": one("SELECT COUNT(*) FROM events WHERE user_id=? AND kind='support'", (uid,)),
        "water_max": one("SELECT COALESCE(MAX(water), 0) FROM checkins WHERE user_id=?", (uid,)),
        "room_items": one("SELECT COUNT(*) FROM inventory WHERE user_id=? AND item LIKE 'room_%'", (uid,)),
        "equipped": bool((db.q1("SELECT equipped FROM pets WHERE user_id=?", (uid,)) or {"equipped": ""})["equipped"]),
        "stages_all": one(
            "SELECT COUNT(*) FROM deadlines d WHERE d.user_id=? AND "
            "(SELECT COUNT(*) FROM subtasks t WHERE t.deadline_id=d.id) >= 3 AND "
            "NOT EXISTS (SELECT 1 FROM subtasks t WHERE t.deadline_id=d.id AND t.done=0)", (uid,)),
        "streak": checkin_streak(uid),
    }
    return s


def checkin_streak(uid: int, today: date | None = None) -> int:
    days = {r["day"] for r in db.q("SELECT day FROM checkins WHERE user_id=? ORDER BY day DESC LIMIT 60", (uid,))}
    d = today or date.today()
    if d.isoformat() not in days:
        d -= timedelta(days=1)
    streak = 0
    while d.isoformat() in days:
        streak += 1
        d -= timedelta(days=1)
    return streak


RULES = {
    "first_done": lambda s: s["done"] >= 1,
    "done_10": lambda s: s["done"] >= 10,
    "on_time_5": lambda s: s["on_time"] >= 5,
    "stages_all": lambda s: s["stages_all"] >= 1,
    "checkin_1": lambda s: s["checkins"] >= 1,
    "streak_7": lambda s: s["streak"] >= 7,
    "journal_1": lambda s: s["journal"] >= 1,
    "journal_10": lambda s: s["journal"] >= 10,
    "breath_5": lambda s: s["breath"] >= 5,
    "warmup_5": lambda s: s["warmup"] >= 5,
    "water_8": lambda s: s["water_max"] >= 8,
    "support_3": lambda s: s["support"] >= 3,
    "zombie": lambda s: s["zombie"] >= 1,
    "stylist": lambda s: s["equipped"],
    "decorator": lambda s: s["room_items"] >= 3,
}


def check_achievements(uid: int) -> list[dict]:
    """Проверяет условия, открывает новые достижения и начисляет за них баллы."""
    have = {r["code"] for r in db.q("SELECT code FROM achievements WHERE user_id=?", (uid,))}
    stats = _stats(uid)
    new = []
    for code, rule in RULES.items():
        if code in have or not rule(stats):
            continue
        db.ex("INSERT OR IGNORE INTO achievements(user_id, code, unlocked_at) VALUES (?,?,?)", (uid, code, db.now()))
        award(uid, "achievement", code)
        _, icon, title, desc = ACH_BY_CODE[code]
        new.append({"code": code, "icon": icon, "title": title, "desc": desc})
    return new


def achievements_list(uid: int) -> list[dict]:
    got = {r["code"]: r["unlocked_at"] for r in db.q("SELECT * FROM achievements WHERE user_id=?", (uid,))}
    return [{"code": c, "icon": i, "title": t, "desc": d, "unlocked_at": got.get(c)} for c, i, t, d in ACHIEVEMENTS]


# ---------- питомец ----------

# id: (название, цена, слот)  — слоты: hat, face, neck, room
SHOP = {
    "hat_beret": ("Берет художника", 40, "hat"),
    "hat_helmet": ("Строительная каска", 60, "hat"),
    "hat_crown": ("Корона за диплом", 150, "hat"),
    "face_glasses": ("Круглые очки", 35, "face"),
    "face_blush": ("Румянец", 15, "face"),
    "neck_scarf": ("Шарф", 30, "neck"),
    "neck_bow": ("Бабочка на защиту", 45, "neck"),
    "room_plant": ("Монстера", 25, "room"),
    "room_lamp": ("Настольная лампа", 30, "room"),
    "room_easel": ("Мольберт", 50, "room"),
    "room_model": ("Макет на подставке", 70, "room"),
    "room_rug": ("Ковёр", 35, "room"),
    "room_poster": ("Постер Корбюзье-стайл", 40, "room"),
    "room_window": ("Окно с видом на горы", 90, "room"),
}
COLORS = ("sand", "mint", "sky", "lilac", "peach", "graphite")
SPECIES = ("cube", "cat", "dog", "fox", "capy", "panda", "penguin", "owl", "bunny", "frog", "dragon")
FEED_COST = 3

# еда: (название, эмодзи, цена, +сытость, +радость)
FOODS = {
    "apple": ("Яблоко", "🍎", 2, 20, 2),
    "cookie": ("Печенье", "🍪", 3, 25, 6),
    "milk": ("Молоко", "🥛", 2, 18, 3),
    "fish": ("Рыбка", "🐟", 4, 35, 5),
    "carrot": ("Морковка", "🥕", 2, 22, 2),
    "bamboo": ("Бамбук", "🎋", 3, 30, 4),
    "pizza": ("Пицца", "🍕", 5, 40, 8),
    "broccoli": ("Брокколи", "🥦", 1, 15, -4),
    "cake": ("Тортик", "🍰", 6, 30, 12),
}
FAVORITES = {
    "cube": "cookie", "cat": "fish", "dog": "pizza", "fox": "apple", "capy": "carrot", "panda": "bamboo",
    "penguin": "fish", "owl": "apple", "bunny": "carrot", "frog": "broccoli", "dragon": "cake",
}
# мини-игры: сколько очков за 1 монету; дневной лимит монет из игр на человека
GAMES = {"catch": 4, "tower": 2, "memory": 1, "bubbles": 5}
GAME_DAILY_CAP = 30
DECAY = {"hunger": 2.0, "joy": 1.5, "energy": 1.0}  # единиц в час
FLOOR = 15  # питомец никогда не «умирает» и не страдает сильно — просто скучает


def _ensure_pet(uid: int):
    row = db.q1("SELECT * FROM pets WHERE user_id=?", (uid,))
    if row is None:
        db.ex("INSERT INTO pets(user_id, updated_at) VALUES (?,?)", (uid, db.now()))
        award(uid, "welcome", "pet")
        row = db.q1("SELECT * FROM pets WHERE user_id=?", (uid,))
    return row


def _decayed(row) -> dict:
    hours = max(0.0, (db.now() - (row["updated_at"] or db.now())) / 3600)
    state = {}
    for k, rate in DECAY.items():
        v = row[k]
        state[k] = v if v <= FLOOR else max(FLOOR, v - rate * hours)
    return state


def pet_state(uid: int) -> dict:
    row = _ensure_pet(uid)
    st = _decayed(row)
    equipped = [x for x in (row["equipped"] or "").split(",") if x]
    owned = [r["item"] for r in db.q("SELECT item FROM inventory WHERE user_id=?", (uid,))]
    avg = (st["hunger"] + st["joy"] + st["energy"]) / 3
    if st["energy"] < 30:
        mood = "sleepy"
    elif st["hunger"] < 35:
        mood = "hungry"
    elif avg >= 70:
        mood = "happy"
    elif avg >= 45:
        mood = "ok"
    else:
        mood = "sad"
    species = row["species"] if row["species"] in SPECIES else "cube"
    return {"name": row["name"], "color": row["color"], "species": species,
            "favorite": FAVORITES.get(species), **{k: round(v) for k, v in st.items()},
            "mood": mood, "equipped": equipped, "owned": owned, "coins": balance(uid)}


def foods_list() -> list[dict]:
    return [{"id": k, "name": n, "emoji": e, "price": p} for k, (n, e, p, _h, _j) in FOODS.items()]


def _charge(uid: int, reason: str, amount: int) -> None:
    import secrets
    award(uid, reason, f"{db.now()}-{secrets.token_hex(4)}", -amount)


def feed(uid: int, food: str) -> tuple[bool, str, str]:
    """Возвращает (успех, сообщение, реакция: love | yum | yuck)."""
    if food not in FOODS:
        return False, "Такой еды нет", ""
    name, _emoji, price, hunger, joy = FOODS[food]
    row = _ensure_pet(uid)
    st = _decayed(row)
    if st["hunger"] >= 97:
        return False, "Уже сыт и доволен 😌", ""
    if balance(uid) < price:
        return False, f"Нужно {price} 🪙 — закрой этап, сделай чекин или сыграй в мини-игру", ""
    _charge(uid, "food", price)
    species = row["species"] if row["species"] in SPECIES else "cube"
    fav = FAVORITES.get(species) == food
    st["hunger"] = min(100.0, st["hunger"] + hunger)
    st["joy"] = max(0.0, min(100.0, st["joy"] + joy + (10 if fav else 0)))
    _save_pet(uid, st)
    if fav:
        return True, f"{name} — моё любимое! 😍", "love"
    if joy < 0 and species != "frog":
        return True, f"Фу, {name.lower()}… но спасибо, полезно 🙃", "yuck"
    return True, "Ням-ням! Спасибо 🧡", "yum"


def game_reward(uid: int, game: str, score: int, day: str) -> tuple[int, str]:
    """Монеты за мини-игру с дневным лимитом. Возвращает (начислено, сообщение)."""
    if game not in GAMES:
        return 0, "Неизвестная игра"
    score = max(0, min(int(score), 500))
    earned_today = db.q1(
        "SELECT COALESCE(SUM(amount), 0) FROM points WHERE user_id=? AND reason='game' AND ref LIKE ?",
        (uid, f"{day}%"))[0]
    left = max(0, GAME_DAILY_CAP - earned_today)
    coins = min(score // GAMES[game], left)
    if coins:
        import secrets
        award(uid, "game", f"{day}-{secrets.token_hex(4)}", coins)
    row = _ensure_pet(uid)
    st = _decayed(row)
    st["joy"] = min(100.0, st["joy"] + 15)
    st["energy"] = max(0.0, st["energy"] - 6)
    _save_pet(uid, st)
    log_event(uid, "game")
    if not left:
        return 0, "Лимит монет из игр на сегодня собран — но играть можно сколько хочешь 🙂"
    return coins, f"+{coins} 🪙" if coins else "Почти! Попробуй ещё раз"


def _save_pet(uid: int, st: dict, **extra) -> None:
    fields = {"hunger": st["hunger"], "joy": st["joy"], "energy": st["energy"], "updated_at": db.now(), **extra}
    cols = ", ".join(f"{k}=?" for k in fields)
    db.ex(f"UPDATE pets SET {cols} WHERE user_id=?", (*fields.values(), uid))


def pet_action(uid: int, action: str) -> tuple[bool, str]:
    row = _ensure_pet(uid)
    st = _decayed(row)
    clamp = lambda v: max(0.0, min(100.0, v))  # noqa: E731
    if action == "feed":
        if balance(uid) < FEED_COST:
            return False, f"Нужно {FEED_COST} 🪙 на угощение — закрой этап или сделай чекин"
        if st["hunger"] >= 95:
            return False, "Уже сыт и доволен 😌"
        _charge(uid, "food", FEED_COST)
        st["hunger"] = clamp(st["hunger"] + 35)
        msg = "Ням! Спасибо 🧡"
    elif action == "wash":
        st["joy"] = clamp(st["joy"] + 10)
        msg = "Буль-буль! Чистенький и довольный 🫧"
    elif action == "tickle":
        st["joy"] = clamp(st["joy"] + 4)
        msg = "Хи-хи-хи! 😆"
    elif action == "play":
        if st["energy"] < 20:
            return False, "Слишком устал для игр — уложи поспать"
        st["joy"] = clamp(st["joy"] + 25)
        st["energy"] = clamp(st["energy"] - 10)
        st["hunger"] = clamp(st["hunger"] - 5)
        msg = "Ура, играем! ✨"
    elif action == "pat":
        st["joy"] = clamp(st["joy"] + 8)
        msg = "Мррр 💛"
    elif action == "sleep":
        st["energy"] = 100.0
        msg = "Zzz… Сладких снов. Тебе тоже стоит отдохнуть 🌙"
    else:
        return False, "Неизвестное действие"
    _save_pet(uid, st)
    return True, msg


def buy(uid: int, item: str) -> tuple[bool, str]:
    if item not in SHOP:
        return False, "Такого товара нет"
    name, price, _slot = SHOP[item]
    if db.q1("SELECT 1 FROM inventory WHERE user_id=? AND item=?", (uid, item)):
        return False, "Уже куплено"
    if balance(uid) < price:
        return False, f"Не хватает 🪙: нужно {price}"
    award(uid, "shop", item, -price)
    db.ex("INSERT INTO inventory(user_id, item) VALUES (?,?)", (uid, item))
    return True, f"Куплено: {name}"


def equip(uid: int, item: str, on: bool) -> tuple[bool, str]:
    if item not in SHOP or SHOP[item][2] == "room":
        return False, "Это нельзя надеть"
    if not db.q1("SELECT 1 FROM inventory WHERE user_id=? AND item=?", (uid, item)):
        return False, "Сначала купи"
    row = _ensure_pet(uid)
    eq = [x for x in (row["equipped"] or "").split(",") if x]
    slot = SHOP[item][2]
    eq = [x for x in eq if SHOP.get(x, ("", 0, ""))[2] != slot]  # в одном слоте — одна вещь
    if on:
        eq.append(item)
    db.ex("UPDATE pets SET equipped=? WHERE user_id=?", (",".join(eq), uid))
    return True, "Надето" if on else "Снято"


def shop_list() -> list[dict]:
    return [{"id": k, "name": n, "price": p, "slot": s} for k, (n, p, s) in SHOP.items()]


def history(uid: int, limit: int = 30) -> list[dict]:
    labels = {"deadline": "Сдана работа", "deadline_ontime": "Вовремя!", "stage": "Этап закрыт",
              "checkin": "Чекин", "journal": "Запись в дневнике", "breath": "Дыхание", "warmup": "Разминка",
              "support": "Поддержка на стене", "achievement": "Достижение", "welcome": "Привет от питомца",
              "food": "Угощение", "shop": "Покупка", "game": "Мини-игра"}
    rows = db.q("SELECT * FROM points WHERE user_id=? ORDER BY id DESC LIMIT ?", (uid, limit))
    return [{"label": labels.get(r["reason"], r["reason"]), "amount": r["amount"], "at": r["created_at"]}
            for r in rows]


def dumps(o) -> str:
    return json.dumps(o, ensure_ascii=False)


def today_str(tz) -> str:
    return datetime.now(tz).date().isoformat()

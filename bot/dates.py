"""Разбор дат на русском (и немного на казахском) и красивый вывод времени.

Понимает: 25.12, 25.12.2026 18:00, 2026-12-25, 15 декабря, 15 дек в 14:00,
сегодня, завтра, послезавтра, через 3 дня, через неделю, через 2 часа,
пт / в пятницу / след. понедельник, 7 неделя / неделя 7 / 7 апта (по началу семестра).
"""
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

WD_SHORT = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]
WD_FULL = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
MON_SHORT = ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]
MON_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
           "сентября", "октября", "ноября", "декабря"]

_KZ_MONTHS = ["қаңтар", "ақпан", "наурыз", "сәуір", "мамыр", "маусым", "шілде", "тамыз",
              "қыркүйек", "қазан", "қараша", "желтоқсан"]
_RU_STEMS = [("янв", 1), ("фев", 2), ("мар", 3), ("апр", 4), ("ма", 5), ("июн", 6), ("июл", 7),
             ("авг", 8), ("сен", 9), ("окт", 10), ("ноя", 11), ("дек", 12)]

_MONTH_WORD = (
    r"(январ\w*|янв\w*|феврал\w*|фев\w*|март\w*|мар\w*|апрел\w*|апр\w*|ма[йяе]\w*|июн\w*|июл\w*|"
    r"август\w*|авг\w*|сентябр\w*|сен\w*|октябр\w*|окт\w*|ноябр\w*|ноя\w*|декабр\w*|дек\w*|"
    + "|".join(m + r"\w*" for m in _KZ_MONTHS) + ")"
)

RE_TIME = re.compile(r"(?<![\d.:])([01]?\d|2[0-3])[:]([0-5]\d)(?![\d:])")
RE_TIME_V = re.compile(r"\bв\s+([01]?\d|2[0-3])(?:\s*(?:ч|час\w*))?(?=\s*(?:$|[,.;!)]))")
RE_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
RE_DMY = re.compile(r"(?<![\d.])(\d{1,2})[./](\d{1,2})(?:[./](\d{4}|\d{2}))?(?![\d])")
RE_TEXT_MONTH = re.compile(r"(?<!\d)(\d{1,2})(?:-?го)?\s+" + _MONTH_WORD + r"\.?(?:\s+(\d{4}))?")
RE_THROUGH = re.compile(r"\bчерез\s+(\d+\s*)?(мин\w*|час\w*|дн\w*|день|недел\w*|месяц\w*)")
RE_REL = re.compile(r"\b(сегодня|завтра|послезавтра|бүгін|ертең)\b")
RE_WEEK_A = re.compile(r"(?<!\d)(\d{1,2})\s*-?\s*(?:я|й|ая|ой|ую|ші|шы)?\s*(?:недел\w*|нед\b\.?|апта\w*|week)")
RE_WEEK_B = re.compile(r"\b(?:недел[яиюе]|нед\.?|апта|week)\s*№?\s*(\d{1,2})(?!\d)")
RE_WEEKDAY = re.compile(
    r"\b(?:(след\w*\.?)\s+)?(понедельник\w*|вторник\w*|сред[ау]|четверг\w*|пятниц[ау]|суббот[ау]|"
    r"воскресень[ея]|пн|вт|ср|чт|пт|сб|вс)\b"
)
_WEEKDAY_IDX = {"пон": 0, "пн": 0, "вто": 1, "вт": 1, "сре": 2, "ср": 2, "чет": 3, "чт": 3,
                "пят": 4, "пт": 4, "суб": 5, "сб": 5, "вос": 6, "вс": 6}

DEFAULT_TIME = time(23, 59)


@dataclass
class Parsed:
    dt: datetime | None          # итоговая дата-время (с часовым поясом)
    rest: str                    # текст без даты — обычно это название задачи
    week: int | None = None      # если указана учебная неделя
    has_time: bool = False


def _month_from_word(word: str) -> int | None:
    for i, m in enumerate(_KZ_MONTHS):
        if word.startswith(m):
            return i + 1
    for stem, n in _RU_STEMS:
        if word.startswith(stem):
            return n
    return None


def _weekday_from_word(word: str) -> int:
    return _WEEKDAY_IDX.get(word[:3], _WEEKDAY_IDX.get(word[:2], 0))


def semester_monday(sem_start: date) -> date:
    return sem_start - timedelta(days=sem_start.weekday())


def week_number(day: date, sem_start: date | None) -> int | None:
    if not sem_start:
        return None
    return (day - semester_monday(sem_start)).days // 7 + 1


def week_end(week: int, sem_start: date) -> date:
    """Суббота указанной учебной недели."""
    return semester_monday(sem_start) + timedelta(days=(week - 1) * 7 + 5)


def _guess_year(d: int, m: int, today: date) -> date:
    candidate = date(today.year, m, d)
    if candidate < today - timedelta(days=60):
        candidate = date(today.year + 1, m, d)
    return candidate


def _cut(text: str, m: re.Match) -> str:
    # заменяем найденный кусок пробелами той же длины, чтобы позиции символов не сдвигались
    return text[: m.start()] + " " * (m.end() - m.start()) + text[m.end():]


def _clean_rest(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip(" -—–:;,|.")
    for _ in range(3):
        text = re.sub(r"^(?:до|к|на|в|во|срок|дедлайн)\b\s*", "", text, flags=re.I).strip(" -—–:;,|.")
        text = re.sub(r"\s*\b(?:до|к|на|в|во|срок|дедлайн)$", "", text, flags=re.I).strip(" -—–:;,|.")
    return text


def extract(text: str, now: datetime, sem_start: date | None = None,
            default_time: time = DEFAULT_TIME, allow_time_only: bool = False) -> Parsed:
    """Находит в тексте дату/время. `now` — текущее время пользователя (aware)."""
    original = text
    low = text.lower().replace("ё", "е")
    work = low
    today = now.date()
    tz = now.tzinfo

    # --- время ---
    t: time | None = None
    m = RE_TIME.search(work)
    if m:
        t = time(int(m.group(1)), int(m.group(2)))
        work = _cut(work, m)
    else:
        m = RE_TIME_V.search(work)
        if m:
            t = time(int(m.group(1)), 0)
            work = _cut(work, m)

    d: date | None = None
    exact: datetime | None = None
    week: int | None = None

    def done(rest_work: str) -> Parsed:
        rest = _rest_from(original, low, rest_work)
        if exact is not None:
            return Parsed(exact, rest, week, True)
        if d is not None:
            return Parsed(datetime.combine(d, t or default_time, tzinfo=tz), rest, week, t is not None)
        if t is not None and allow_time_only:
            dt = datetime.combine(today, t, tzinfo=tz)
            if dt <= now:
                dt += timedelta(days=1)
            return Parsed(dt, rest, None, True)
        return Parsed(None, rest if week is not None else original.strip(), week, t is not None)

    # --- ISO ---
    for m in RE_ISO.finditer(work):
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            return done(_cut(work, m))
        except ValueError:
            continue
    # --- дд.мм(.гггг) ---
    for m in RE_DMY.finditer(work):
        try:
            dd, mm = int(m.group(1)), int(m.group(2))
            if m.group(3):
                yy = int(m.group(3))
                yy = yy + 2000 if yy < 100 else yy
                d = date(yy, mm, dd)
            else:
                d = _guess_year(dd, mm, today)
            return done(_cut(work, m))
        except ValueError:
            continue
    # --- 15 декабря ---
    for m in RE_TEXT_MONTH.finditer(work):
        mon = _month_from_word(m.group(2))
        if not mon:
            continue
        try:
            dd = int(m.group(1))
            d = date(int(m.group(3)), mon, dd) if m.group(3) else _guess_year(dd, mon, today)
            return done(_cut(work, m))
        except ValueError:
            continue
    # --- через N ... ---
    m = RE_THROUGH.search(work)
    if m:
        n = int(m.group(1)) if m.group(1) else 1
        unit = m.group(2)
        if unit.startswith("мин"):
            exact = (now + timedelta(minutes=n)).replace(second=0, microsecond=0)
        elif unit.startswith("час"):
            exact = (now + timedelta(hours=n)).replace(second=0, microsecond=0)
        elif unit.startswith("недел"):
            d = today + timedelta(days=7 * n)
        elif unit.startswith("месяц"):
            d = today + timedelta(days=30 * n)
        else:
            d = today + timedelta(days=n)
        return done(_cut(work, m))
    # --- сегодня / завтра ---
    m = RE_REL.search(work)
    if m:
        word = m.group(1)
        shift = {"сегодня": 0, "бүгін": 0, "завтра": 1, "ертең": 1, "послезавтра": 2}[word]
        d = today + timedelta(days=shift)
        return done(_cut(work, m))
    # --- учебная неделя ---
    m = RE_WEEK_A.search(work) or RE_WEEK_B.search(work)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 25:
            week = n
            if sem_start:
                d = week_end(n, sem_start)
            return done(_cut(work, m))
    # --- день недели ---
    m = RE_WEEKDAY.search(work)
    if m:
        wd = _weekday_from_word(m.group(2))
        ahead = (wd - today.weekday()) % 7
        d = today + timedelta(days=ahead)
        if m.group(1):
            d += timedelta(days=7 if ahead != 0 else 7)
        elif ahead == 0 and datetime.combine(d, t or default_time, tzinfo=tz) <= now:
            d += timedelta(days=7)
        return done(_cut(work, m))

    return done(work)


def _rest_from(original: str, low: str, work: str) -> str:
    """Оставшийся текст в исходном регистре (вырезанные фрагменты заменены пробелами)."""
    if len(original) != len(work):
        return _clean_rest(work)
    chars = [" " if (w == " " and l != " ") else o for o, l, w in zip(original, low, work)]
    return _clean_rest("".join(chars))


def parse(text: str, now: datetime, sem_start: date | None = None) -> datetime | None:
    return extract(text, now, sem_start, allow_time_only=True).dt


# ---------- вывод ----------

def fmt_dt(dt: datetime, now: datetime | None = None, with_wd: bool = True) -> str:
    s = f"{dt.day} {MON_SHORT[dt.month - 1]}"
    if now is None or dt.year != now.year:
        s += f" {dt.year}"
    s += f", {dt:%H:%M}"
    if with_wd:
        s = f"{WD_SHORT[dt.weekday()]}, " + s
    return s


def fmt_date(d: date) -> str:
    return f"{d.day} {MON_GEN[d.month - 1]} {d.year}"


def human_delta(seconds: float) -> str:
    s = abs(int(seconds))
    days, r = divmod(s, 86400)
    hours, r = divmod(r, 3600)
    minutes = r // 60
    if days >= 1:
        txt = f"{days} дн" + (f" {hours} ч" if hours and days < 3 else "")
    elif hours >= 1:
        txt = f"{hours} ч" + (f" {minutes} мин" if minutes and hours < 3 else "")
    else:
        txt = f"{max(minutes, 1)} мин"
    return f"через {txt}" if seconds >= 0 else f"просрочено на {txt}"


OFFSET_LABELS = {
    20160: "за 2 недели",
    10080: "за неделю",
    4320: "за 3 дня",
    2880: "за 2 дня",
    1440: "за день",
    720: "за 12 часов",
    180: "за 3 часа",
    60: "за 1 час",
}


def offset_label(minutes: int) -> str:
    return OFFSET_LABELS.get(minutes) or f"за {minutes} мин"

"""Чтение силлабуса (PDF / DOCX / TXT) и поиск контрольных точек со сроками."""
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from xml.etree import ElementTree as ET

from . import dates

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def extract_text(data: bytes, filename: str) -> str:
    name = filename.lower()
    if name.endswith(".pdf"):
        return _pdf_text(data)
    if name.endswith(".docx"):
        return _docx_text(data)
    if name.endswith((".txt", ".md", ".csv")):
        for enc in ("utf-8-sig", "cp1251", "utf-16"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
    return ""


def _pdf_text(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    try:
        reader = PdfReader(io.BytesIO(data))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception:
        return ""


def _docx_text(data: bytes) -> str:
    """Абзацы и строки таблиц (ячейки через « | »), в порядке следования в документе."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("word/document.xml")
    except Exception:
        return ""
    # DOCX никогда не содержит DTD — отбрасываем такие файлы (защита от XML-бомб)
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        return ""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return ""
    body = root.find(f"{W_NS}body")
    if body is None:
        return ""
    lines: list[str] = []

    def para_text(p) -> str:
        return "".join(t.text or "" for t in p.iter(f"{W_NS}t")).strip()

    def walk(el):
        for child in el:
            if child.tag == f"{W_NS}p":
                txt = para_text(child)
                if txt:
                    lines.append(txt)
            elif child.tag == f"{W_NS}tbl":
                for tr in child.iter(f"{W_NS}tr"):
                    cells = []
                    for tc in tr.findall(f"{W_NS}tc"):
                        cell = " ".join(para_text(p) for p in tc.iter(f"{W_NS}p")).strip()
                        cells.append(cell)
                    row = " | ".join(c for c in cells if c)
                    if row:
                        lines.append(row)
            elif child.tag == f"{W_NS}sdt":
                content = child.find(f"{W_NS}sdtContent")
                if content is not None:
                    walk(content)

    walk(body)
    return "\n".join(lines)


# Ключевые слова контрольных точек -> тип работы
KEYWORDS: list[tuple[str, str]] = [
    (r"\bрк\s*-?\s*[12]\b|рубежн|midterm|endterm|аралық бақылау|бақылау", "rk"),
    (r"экзамен|емтихан|зач[её]т|итогов\w* контрол|final exam", "exam"),
    (r"клаузур", "klauzura"),
    (r"просмотр|кафедральн\w* просмотр|көрсетілім", "review"),
    (r"подач|планшет|защит", "submit"),
    (r"макет", "model"),
    (r"эскиз|форэскиз", "sketch"),
    (r"курсов\w* (?:проект|работ)", "project"),
    (r"\bсро\b|\bсрс\b|\bсрсп\b|\bсроп\b|\bсөж\b|реферат|эссе|доклад|презентац", "sro"),
    (r"чертеж|чертёж|графическ", "drawings"),
    (r"визуализ|рендер", "render"),
    (r"тест|коллоквиум|контрольн\w* работ|сдач|дедлайн|deadline|тапсыр", "other"),
]
_KW = [(re.compile(p, re.I), k) for p, k in KEYWORDS]
RE_LEADING_WEEK = re.compile(r"^\s*(\d{1,2})\s*(?:[|.)]|\s+\|)")
RE_RK = re.compile(r"\b(?:рк|рубежн\w*\s+контрол\w*)\s*-?\s*(?:№\s*)?([12])\b", re.I)


@dataclass
class Candidate:
    title: str
    kind: str
    due: datetime | None
    week: int | None
    line: str
    guessed: bool = False
    selected: bool = True


def detect_kind(text: str) -> str | None:
    for rx, kind in _KW:
        if rx.search(text):
            return kind
    return None


def _make_title(line: str, kind: str) -> str:
    m = RE_RK.search(line)
    if m:
        return f"РК{m.group(1)}"
    clean = re.sub(r"\s*\|\s*", " · ", line)
    clean = re.sub(r"\s+", " ", clean).strip(" ·-—:;,.")
    if len(clean) > 70:
        clean = clean[:67].rsplit(" ", 1)[0] + "…"
    return clean or KIND_FALLBACK.get(kind, "Контрольная точка")


KIND_FALLBACK = {"rk": "Рубежный контроль", "exam": "Экзамен", "review": "Просмотр", "submit": "Подача"}


def find_candidates(text: str, now: datetime, sem_start: date | None) -> list[Candidate]:
    has_weeks = bool(re.search(r"недел|апта|week", text, re.I))
    result: list[Candidate] = []
    seen: set[tuple[str, str]] = set()
    rk_found: set[str] = set()

    for raw in text.splitlines():
        line = raw.strip()
        if len(line) < 3 or len(line) > 400:
            continue
        kind = detect_kind(line)
        if not kind:
            continue
        parsed = dates.extract(line, now, sem_start)
        week = parsed.week
        due = parsed.dt
        if due is None and week is None and has_weeks:
            m = RE_LEADING_WEEK.match(line)
            if m and 1 <= int(m.group(1)) <= 20:
                week = int(m.group(1))
                if sem_start:
                    due = datetime.combine(dates.week_end(week, sem_start), dates.DEFAULT_TIME, tzinfo=now.tzinfo)
        title = _make_title(line, kind)
        rk = RE_RK.search(line)
        if due is None and week is None:
            # строки без срока пропускаем, но РК запоминаем — ниже подставим типичную неделю
            continue
        key = (title.lower(), due.isoformat() if due else f"w{week}")
        if key in seen:
            continue
        seen.add(key)
        if rk:
            rk_found.add(rk.group(1))
        result.append(Candidate(title, kind, due, week, line))

    # РК1/РК2 почти всегда есть в силлабусе — если сроков не нашли, предлагаем типичные недели
    for num, week in (("1", 7), ("2", 15)):
        if num not in rk_found and re.search(rf"\bрк\s*-?\s*{num}\b|рубежн\w*\s+контрол\w*\s*(?:№\s*)?{num}",
                                             text, re.I):
            due = None
            if sem_start:
                due = datetime.combine(dates.week_end(week, sem_start), dates.DEFAULT_TIME, tzinfo=now.tzinfo)
            result.append(Candidate(f"РК{num}", "rk", due, week, f"РК{num} — обычно {week}-я неделя",
                                    guessed=True, selected=False))

    result.sort(key=lambda c: (c.due is None, c.due or now, c.week or 0))
    for c in result:
        if c.due is None or c.due < now:
            c.selected = False
    return result[:40]

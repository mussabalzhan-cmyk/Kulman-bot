"""Тесты логики без Telegram: python -m unittest discover -s tests"""
import io
import os
import sys
import unittest
import zipfile
from datetime import date, datetime
from zoneinfo import ZoneInfo

os.environ["DB_PATH"] = ":memory:"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot import dates, grading, ics, syllabus  # noqa: E402

TZ = ZoneInfo("Asia/Almaty")
NOW = datetime(2026, 11, 28, 12, 0, tzinfo=TZ)  # суббота
SEM = date(2026, 9, 1)  # вторник -> неделя 1 начинается в пн 31.08


class DatesTest(unittest.TestCase):
    def p(self, text, **kw):
        return dates.extract(text, NOW, SEM, **kw)

    def test_dmy(self):
        r = self.p("Эскиз фасада 05.12 14:00")
        self.assertEqual(r.dt, datetime(2026, 12, 5, 14, 0, tzinfo=TZ))
        self.assertEqual(r.rest, "Эскиз фасада")

    def test_dmy_default_time_and_next_year(self):
        r = self.p("Экзамен 15.01")
        self.assertEqual(r.dt, datetime(2027, 1, 15, 23, 59, tzinfo=TZ))

    def test_full_year(self):
        self.assertEqual(self.p("10.02.2027").dt.date(), date(2027, 2, 10))

    def test_text_month(self):
        r = self.p("Подача планшетов до 15 декабря в 10:00")
        self.assertEqual(r.dt, datetime(2026, 12, 15, 10, 0, tzinfo=TZ))
        self.assertEqual(r.rest, "Подача планшетов")

    def test_kz_month(self):
        self.assertEqual(self.p("20 желтоқсан").dt.date(), date(2026, 12, 20))

    def test_relative(self):
        self.assertEqual(self.p("Клаузура завтра 9:00").dt, datetime(2026, 11, 29, 9, 0, tzinfo=TZ))
        self.assertEqual(self.p("через 3 дня").dt.date(), date(2026, 12, 1))
        self.assertEqual(self.p("через неделю").dt.date(), date(2026, 12, 5))
        self.assertEqual(self.p("через 2 часа").dt, datetime(2026, 11, 28, 14, 0, tzinfo=TZ))
        self.assertEqual(self.p("послезавтра").dt.date(), date(2026, 11, 30))

    def test_weekday(self):
        r = self.p("Макет до пт 10:00")
        self.assertEqual(r.dt, datetime(2026, 12, 4, 10, 0, tzinfo=TZ))
        self.assertEqual(r.rest, "Макет")
        self.assertEqual(self.p("в понедельник").dt.date(), date(2026, 11, 30))
        # сегодня суббота 12:00 — «сб 10:00» уже прошло, значит следующая суббота
        self.assertEqual(self.p("сб 10:00").dt.date(), date(2026, 12, 5))

    def test_week(self):
        r = self.p("РК1 7 неделя")
        self.assertEqual(r.week, 7)
        # пн 31.08 + 6 недель + 5 дней = сб 17.10
        self.assertEqual(r.dt.date(), date(2026, 10, 17))
        self.assertEqual(self.p("неделя 15").dt.date(), date(2026, 12, 12))
        self.assertEqual(self.p("8 апта").week, 8)

    def test_week_without_semester(self):
        r = dates.extract("РК2 15 неделя", NOW, None)
        self.assertIsNone(r.dt)
        self.assertEqual(r.week, 15)

    def test_through_weeks_not_semester_week(self):
        self.assertEqual(self.p("через 2 недели").dt.date(), date(2026, 12, 12))

    def test_no_date(self):
        r = self.p("Купить пенокартон")
        self.assertIsNone(r.dt)
        self.assertFalse(self.p("в 2 корпусе").has_time)

    def test_time_only(self):
        self.assertEqual(dates.parse("18:00", NOW), datetime(2026, 11, 28, 18, 0, tzinfo=TZ))
        self.assertEqual(dates.parse("10:00", NOW), datetime(2026, 11, 29, 10, 0, tzinfo=TZ))

    def test_iso_and_invalid(self):
        self.assertEqual(self.p("2026-12-24").dt.date(), date(2026, 12, 24))
        self.assertIsNone(self.p("32.13").dt)

    def test_week_number(self):
        self.assertEqual(dates.week_number(date(2026, 9, 1), SEM), 1)
        self.assertEqual(dates.week_number(date(2026, 11, 28), SEM), 13)

    def test_human(self):
        self.assertEqual(dates.human_delta(2 * 86400 + 5 * 3600), "через 2 дн 5 ч")
        self.assertEqual(dates.human_delta(-3600), "просрочено на 1 ч")
        self.assertEqual(dates.human_delta(30), "через 1 мин")


class GradingTest(unittest.TestCase):
    def test_letters(self):
        self.assertEqual(grading.letter(95)[0], "A")
        self.assertEqual(grading.letter(94.5)[0], "A")
        self.assertEqual(grading.letter(94.4)[0], "A-")
        self.assertEqual(grading.letter(50)[0], "D")
        self.assertEqual(grading.letter(49)[0], "F")

    def test_final(self):
        self.assertAlmostEqual(grading.final_score(80, 90, 90), 0.6 * 85 + 0.4 * 90)
        self.assertLess(grading.final_score(100, 100, 40), 50)  # экзамен не сдан

    def test_needed(self):
        # РД 85: для A (95) нужно (94.5 - 51) / 0.4 = 108.75 -> недостижимо
        self.assertIsNone(grading.needed_exam(85, 95))
        # для B+ (85): (84.5 - 51) / 0.4 = 83.75 -> 84
        self.assertEqual(grading.needed_exam(85, 85), 84)
        fin = grading.final_score(85, 85, 84)
        self.assertEqual(grading.letter(fin)[0], "B+")
        # минимум — 50
        self.assertEqual(grading.needed_exam(95, 50), 50)

    def test_gpa(self):
        self.assertAlmostEqual(grading.gpa([(95, 8), (80, 2)]), (4.0 * 8 + 3.0 * 2) / 10)
        self.assertIsNone(grading.gpa([]))


def make_docx(paragraphs, table_rows):
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    p = "".join(f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>" for t in paragraphs)
    rows = "".join("<w:tr>" + "".join(f"<w:tc><w:p><w:r><w:t>{c}</w:t></w:r></w:p></w:tc>" for c in r) + "</w:tr>"
                   for r in table_rows)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><w:document {ns}><w:body>{p}<w:tbl>{rows}</w:tbl></w:body></w:document>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


class SyllabusTest(unittest.TestCase):
    def test_docx_and_candidates(self):
        data = make_docx(
            ["Силлабус дисциплины «Архитектурное проектирование 3»", "Календарный план"],
            [["Неделя", "Тема", "Контроль"],
             ["3", "Анализ участка", "Просмотр предпроектного анализа"],
             ["7", "Эскиз", "РК1, кафедральный просмотр эскиза"],
             ["10", "Разработка", "Клаузура 4 часа"],
             ["15", "Подача", "РК2, подача планшетов"]],
        )
        text = syllabus.extract_text(data, "syl.docx")
        self.assertIn("Просмотр предпроектного анализа", text)
        cands = syllabus.find_candidates(text, NOW, SEM)
        titles = [c.title for c in cands]
        self.assertIn("РК1", titles)
        self.assertIn("РК2", titles)
        rk1 = next(c for c in cands if c.title == "РК1")
        self.assertEqual(rk1.week, 7)
        self.assertEqual(rk1.due.date(), date(2026, 10, 17))
        self.assertTrue(any(c.kind == "klauzura" and c.week == 10 for c in cands))

    def test_explicit_dates(self):
        text = "Сдача макета — 12.12.2026\nЭкзамен по расписанию сессии\nЛекция 1. Введение"
        cands = syllabus.find_candidates(text, NOW, SEM)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0].kind, "model")
        self.assertEqual(cands[0].due.date(), date(2026, 12, 12))

    def test_typical_rk_guess(self):
        cands = syllabus.find_candidates("Формы контроля: РК1, РК2, экзамен.", NOW, SEM)
        self.assertEqual({c.title for c in cands}, {"РК1", "РК2"})
        self.assertTrue(all(c.guessed and not c.selected for c in cands))

    def test_docx_bomb_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("word/document.xml", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>')
        self.assertEqual(syllabus.extract_text(buf.getvalue(), "x.docx"), "")


class IcsTest(unittest.TestCase):
    def test_build(self):
        row = {"id": 1, "title": "Эскиз; фасад, вариант 2", "subject_name": "Архпроект", "kind": "sketch",
               "notes": None, "due_at": 1765000000}
        out = ics.build([row], 1764000000).decode("utf-8")
        self.assertIn("BEGIN:VEVENT", out)
        self.assertIn("Эскиз\\; фасад\\, вариант 2", out.replace("\r\n ", ""))
        self.assertTrue(all(len(l.encode()) <= 75 for l in out.split("\r\n")))


if __name__ == "__main__":
    unittest.main()

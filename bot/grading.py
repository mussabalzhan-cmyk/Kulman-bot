"""Балльно-рейтинговая буквенная система (кредитная технология РК).

Итоговая оценка = РД × (1 − w) + Экзамен × w, где
  РД (рейтинг допуска) = (РК1 + РК2) / 2, w — вес экзамена (обычно 40%).
Допуск к экзамену — РД ≥ 50; экзамен считается сданным при ≥ 50 баллах.
"""
import math

# (минимальный балл, буква, GPA, традиционная оценка)
SCALE = [
    (95, "A", 4.00, "отлично"),
    (90, "A-", 3.67, "отлично"),
    (85, "B+", 3.33, "хорошо"),
    (80, "B", 3.00, "хорошо"),
    (75, "B-", 2.67, "хорошо"),
    (70, "C+", 2.33, "удовлетворительно"),
    (65, "C", 2.00, "удовлетворительно"),
    (60, "C-", 1.67, "удовлетворительно"),
    (55, "D+", 1.33, "удовлетворительно"),
    (50, "D", 1.00, "удовлетворительно"),
    (0, "F", 0.00, "неудовлетворительно"),
]

PASS_MIN = 50


def round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


def letter(score: float) -> tuple[str, float, str]:
    s = round_half_up(score)
    for minimum, let, gpa, trad in SCALE:
        if s >= minimum:
            return let, gpa, trad
    return "F", 0.0, "неудовлетворительно"


def admission(rk1: float | None, rk2: float | None) -> float | None:
    if rk1 is None or rk2 is None:
        return None
    return (rk1 + rk2) / 2


def final_score(rk1, rk2, exam, exam_weight: int = 40) -> float | None:
    rd = admission(rk1, rk2)
    if rd is None or exam is None:
        return None
    if exam < PASS_MIN:
        # экзамен не сдан — итог не может быть положительным
        return min(rd * (1 - exam_weight / 100) + exam * exam_weight / 100, 49)
    w = exam_weight / 100
    return rd * (1 - w) + exam * w


def needed_exam(rd: float, target: int, exam_weight: int = 40) -> int | None:
    """Минимальный балл за экзамен, чтобы итог был ≥ target. None — недостижимо."""
    w = exam_weight / 100
    need = (target - 0.5 - rd * (1 - w)) / w  # учитываем округление итоговой оценки
    need = max(PASS_MIN, math.ceil(need - 1e-9))
    return need if need <= 100 else None


def needed_table(rd: float, exam_weight: int = 40) -> list[tuple[str, int, int | None]]:
    """[(буква, порог, нужный балл на экзамене)] для всех положительных оценок."""
    rows = []
    for minimum, let, _gpa, _trad in SCALE[:-1]:
        rows.append((let, minimum, needed_exam(rd, minimum, exam_weight)))
    return rows


def gpa(items: list[tuple[float, int]]) -> float | None:
    """items: [(итоговый балл, кредиты)] -> средневзвешенный GPA."""
    total_credits = sum(c for _, c in items if c)
    if not total_credits:
        return None
    return sum(letter(score)[1] * c for score, c in items if c) / total_credits

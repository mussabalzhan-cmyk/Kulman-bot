"""Экспорт дедлайнов в календарь iCalendar (.ics) — Google Calendar, Apple, Outlook."""
from datetime import datetime, timezone

from .texts import kind_name


def _esc(text: str) -> str:
    return (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _utc(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _fold(line: str) -> str:
    """RFC 5545: строки длиннее 75 байт переносятся."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > 73:
            out.append(cur)
            cur = " " + ch
        else:
            cur += ch
    out.append(cur)
    return "\r\n".join(out)


def build(deadlines, stamp: int) -> bytes:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//KazGASA Deadline Bot//RU",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:Дедлайны (учёба)",
    ]
    for d in deadlines:
        summary = d["title"]
        if d["subject_name"]:
            summary = f"{summary} — {d['subject_name']}"
        desc = kind_name(d["kind"])
        if d["notes"]:
            desc += "\n" + d["notes"]
        lines += [
            "BEGIN:VEVENT",
            f"UID:deadline-{d['id']}@kazgasa-bot",
            f"DTSTAMP:{_utc(stamp)}",
            f"DTSTART:{_utc(d['due_at'] - 3600)}",
            f"DTEND:{_utc(d['due_at'])}",
            f"SUMMARY:{_esc('⏰ ' + summary)}",
            f"DESCRIPTION:{_esc(desc)}",
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{_esc(summary)}",
            "TRIGGER:-P1D",
            "END:VALARM",
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{_esc(summary)}",
            "TRIGGER:-PT3H",
            "END:VALARM",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return ("\r\n".join(_fold(l) for l in lines) + "\r\n").encode("utf-8")

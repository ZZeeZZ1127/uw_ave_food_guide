"""Turn Google Places opening hours into the guide's Chinese format, in plain code.

    ["Monday: 11:00 AM – 9:30 PM", ..., "Sunday: Closed"]
        -> "周一至周六 11:00–21:30；周日休息"
"""

from __future__ import annotations

import datetime as dt
import re

DAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAYS_ZH = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

TIME = re.compile(r"^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)?$", re.I)


def _clean(text: str) -> str:
    # Google puts thin / narrow no-break spaces around the dash and before AM/PM.
    for ch in (" ", " ", " "):
        text = text.replace(ch, " ")
    return re.sub(r"\s+", " ", text.replace("—", "–").replace(" - ", " – ")).strip()


def _to_24h(hour: int, minute: int, meridiem: str) -> tuple[int, int]:
    meridiem = meridiem.upper()
    if meridiem == "AM":
        hour = 0 if hour == 12 else hour
    else:
        hour = 12 if hour == 12 else hour + 12
    return hour, minute


def _range(text: str) -> str | None:
    """'11:00 AM – 9:30 PM' -> '11:00–21:30'; None if unreadable."""
    parts = [p.strip() for p in text.split("–")]
    if len(parts) != 2:
        return None
    a, b = TIME.match(parts[0]), TIME.match(parts[1])
    if not a or not b or not b.group(3):
        return None
    end_h, end_m = _to_24h(int(b.group(1)), int(b.group(2) or 0), b.group(3))
    if a.group(3):
        start_h, start_m = _to_24h(int(a.group(1)), int(a.group(2) or 0), a.group(3))
    else:  # "5:00 – 9:00 PM": the start shares the end's AM/PM unless that is later
        start_h, start_m = _to_24h(int(a.group(1)), int(a.group(2) or 0), b.group(3))
        if (start_h, start_m) > (end_h, end_m):
            start_h, start_m = _to_24h(int(a.group(1)), int(a.group(2) or 0), "AM")
    if (end_h, end_m) == (0, 0):
        end_h = 24  # closing at midnight
    return f"{start_h}:{start_m:02d}–{end_h}:{end_m:02d}"


def day_hours(description: str) -> tuple[str, str] | None:
    """'Monday: 11:00 AM – 9:30 PM, 5:00 – 9:00 PM' -> ('Monday', '11:00–21:30，...')."""
    line = _clean(description)
    if ":" not in line:
        return None
    day, _, rest = line.partition(":")
    day, rest = day.strip(), rest.strip()
    if day not in DAYS_EN:
        return None
    if rest.lower() == "closed":
        return day, "休息"
    if rest.lower() == "open 24 hours":
        return day, "24 小时"
    ranges = [_range(r) for r in rest.split(",")]
    if not ranges or any(r is None for r in ranges):
        return None
    return day, "，".join(ranges)  # type: ignore[arg-type]


def _group(days: list[int]) -> str:
    if len(days) == 7:
        return "每天"
    runs: list[list[int]] = []
    for d in days:
        if runs and runs[-1][-1] == d - 1:
            runs[-1].append(d)
        else:
            runs.append([d])
    names = []
    for run in runs:
        if len(run) >= 3:
            names.append(f"{DAYS_ZH[run[0]]}至{DAYS_ZH[run[-1]]}")
        else:
            names.extend(DAYS_ZH[d] for d in run)
    return "、".join(names)


def weekly_chinese(descriptions: list[str] | None) -> str | None:
    """Google's 7 weekday lines -> one Chinese line, or None if any line is unreadable."""
    if not descriptions or len(descriptions) != 7:
        return None
    by_day: dict[str, str] = {}
    for line in descriptions:
        parsed = day_hours(line)
        if not parsed:
            return None
        by_day[parsed[0]] = parsed[1]
    if len(by_day) != 7:
        return None
    groups: dict[str, list[int]] = {}
    for i, day in enumerate(DAYS_EN):
        groups.setdefault(by_day[day], []).append(i)
    ordered = sorted(groups.items(), key=lambda item: item[1][0])
    parts = []
    for hours, days in ordered:
        label = _group(days)
        parts.append(f"{label}{hours}" if hours == "休息" else f"{label} {hours}")
    return "；".join(parts)


DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
ZH_GROUP = re.compile(r"^((?:每天|周[一二三四五六日](?:至周[一二三四五六日])?)(?:、周[一二三四五六日](?:至周[一二三四五六日])?)*)\s*(.+)$")
ZH_RANGE = re.compile(r"^(\d{1,2}):(\d{2})\s*[–—~-]\s*(\d{1,2}):(\d{2})$")


def _zh_days(label: str) -> list[int]:
    if label == "每天":
        return list(range(7))
    days: list[int] = []
    for part in label.split("、"):
        first, _, last = part.partition("至")
        a = DAYS_ZH.index(first)
        b = DAYS_ZH.index(last) if last else a
        days += [d % 7 for d in range(a, (b if b >= a else b + 7) + 1)]
    return days


def _zh_ranges(text: str) -> list[list[str]] | None:
    if text == "休息":
        return []
    if text.replace(" ", "") == "24小时":
        return [["00:00", "24:00"]]
    ranges = []
    for part in re.split(r"[，,]", text):
        m = ZH_RANGE.match(part.strip())
        if not m:
            return None
        h1, m1, h2, m2 = map(int, m.groups())
        if h1 > 23 or m1 > 59 or m2 > 59 or h2 * 60 + m2 > 24 * 60:
            return None
        ranges.append([f"{h1:02d}:{m1:02d}", f"{h2:02d}:{m2:02d}"])
    return ranges


def structured(line: str | None) -> dict[str, list[list[str]]] | None:
    """The guide's Chinese hours line as data the site can compute with ("open now?").

        "周一至周六 11:00–21:30；周日休息" -> {"mon": [["11:00", "21:30"]], ..., "sun": []}

    A closing time earlier than its opening time means the next day (17:00 to 02:00).
    Returns None unless the line covers each of the 7 days exactly once.
    """
    week: dict[str, list[list[str]]] = {}
    for part in re.split(r"[；;]", (line or "").strip()):
        m = ZH_GROUP.match(part.strip())
        ranges = _zh_ranges(m.group(2).strip()) if m else None
        if m is None or ranges is None:
            return None
        for d in _zh_days(m.group(1)):
            if DAY_KEYS[d] in week:
                return None
            week[DAY_KEYS[d]] = ranges
    return {k: week[k] for k in DAY_KEYS} if len(week) == 7 else None


def holidays_this_week(place: dict, today: dt.date) -> list[dict]:
    """Days Google marks as special this week, with that day's actual hours."""
    out = []
    this_week = {}
    for line in place.get("thisWeekHours") or []:
        parsed = day_hours(line)
        if parsed:
            this_week[parsed[0]] = parsed[1]
    for iso in place.get("specialDaysThisWeek") or []:
        try:
            date = dt.date.fromisoformat(iso)
        except ValueError:
            continue
        if date < today:
            continue
        hours = this_week.get(DAYS_EN[date.weekday()])
        if hours:
            out.append({"date": iso, "text": hours if hours == "休息" else f"特别时间 {hours}"})
    return out


if __name__ == "__main__":
    sample = [
        "Monday: 11:00 AM – 9:30 PM",
        "Tuesday: 11:00 AM – 9:30 PM",
        "Wednesday: 11:00 AM – 9:30 PM",
        "Thursday: 11:00 AM – 9:30 PM",
        "Friday: 11:00 AM – 10:00 PM",
        "Saturday: 11:30 AM – 3:00 PM, 5:00 – 10:00 PM",
        "Sunday: Closed",
    ]
    print(weekly_chinese(sample))
    print(weekly_chinese([f"{d}: 11:00 AM – 12:00 AM" for d in DAYS_EN]))

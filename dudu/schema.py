"""The fields Dudu may write into js/dudu-updates.js, and how to check a value.

validate_field() is what the validation hook (checkpoint 3) runs on every proposal
before it can reach the dashboard.
"""

from __future__ import annotations

import re
from typing import Any

STATUSES = ("open", "temporarily_closed", "permanently_closed", "moved")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# field -> human label shown on the dashboard and site
FIELDS: dict[str, str] = {
    "status": "营业状态",
    "hours": "营业时间",
    "holidayHours": "节假日时间",
    "specials": "新品 / 特色",
    "deals": "优惠",
    "events": "活动",
    "reviewSummary": "近期评价",
    "location": "地址 / 坐标",
}

# Rough box around Seattle + Bellevue; a coordinate outside it is surely wrong.
LAT_RANGE = (47.4, 47.9)
LNG_RANGE = (-122.5, -122.0)


def _text(value: Any, limit: int) -> list[str]:
    if not isinstance(value, str) or not value.strip():
        return ["must be non-empty text"]
    if len(value) > limit:
        return [f"too long ({len(value)} > {limit} characters)"]
    return []


def _dated_list(value: Any, date_key: str, required: bool) -> list[str]:
    if not isinstance(value, list):
        return ["must be a list"]
    errors: list[str] = []
    for i, item in enumerate(value):
        if not isinstance(item, dict):
            errors.append(f"item {i} must be an object")
            continue
        errors += [f"item {i}: text {e}" for e in _text(item.get("text"), 80)]
        date = item.get(date_key)
        if date is None and required:
            errors.append(f"item {i}: missing {date_key}")
        elif date is not None and not (isinstance(date, str) and DATE.match(date)):
            errors.append(f"item {i}: {date_key} must be YYYY-MM-DD")
    return errors


def validate_field(field: str, value: Any) -> list[str]:
    """Return a list of problems with `value` for `field` (empty list = valid)."""
    if field not in FIELDS:
        return [f"unknown field {field!r}; allowed: {', '.join(FIELDS)}"]
    if value is None:
        return []  # None means "clear this field"
    if field == "status":
        return [] if value in STATUSES else [f"must be one of {STATUSES}"]
    if field == "hours":
        return _text(value, 120)
    if field == "reviewSummary":
        return _text(value, 120)
    if field == "specials":
        if not isinstance(value, list) or not all(isinstance(s, str) and s.strip() for s in value):
            return ["must be a list of non-empty strings"]
        return [f"item too long: {s[:20]}…" for s in value if len(s) > 40]
    if field == "holidayHours":
        return _dated_list(value, "date", required=True)
    if field == "deals":
        return _dated_list(value, "until", required=False)
    if field == "events":
        return _dated_list(value, "date", required=False)
    if field == "location":
        if not isinstance(value, dict):
            return ["must be an object with address, dataAddr, lat, lng"]
        errors = []
        for key in ("address", "dataAddr"):
            errors += [f"{key} {e}" for e in _text(value.get(key), 160)]
        lat, lng = value.get("lat"), value.get("lng")
        if not isinstance(lat, (int, float)) or not LAT_RANGE[0] <= lat <= LAT_RANGE[1]:
            errors.append(f"lat {lat!r} is outside the Seattle area")
        if not isinstance(lng, (int, float)) or not LNG_RANGE[0] <= lng <= LNG_RANGE[1]:
            errors.append(f"lng {lng!r} is outside the Seattle area")
        return errors
    return []

"""Dudu's data layer: read the site's restaurants, read/write Dudu's overlay and proposal queue.

Files it touches (paths relative to the site repo root):
    js/restaurants.js       hand-curated data. Dudu only READS it, never writes it.
    js/dudu-updates.js      Dudu's overlay: approved live info, loaded by the site.
    dudu/data/proposals.json  pending / approved / rejected proposals (local, not deployed).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
from pathlib import Path
from typing import Any

import json5

DUDU_DIR = Path(__file__).resolve().parent
SITE_DIR = DUDU_DIR.parent
RESTAURANTS_JS = SITE_DIR / "js" / "restaurants.js"
OVERLAY_JS = SITE_DIR / "js" / "dudu-updates.js"
DATA_DIR = DUDU_DIR / "data"
PROPOSALS_JSON = DATA_DIR / "proposals.json"

OVERLAY_HEADER = (
    "// Written by Dudu (dudu/store.py). Do not edit by hand: approve changes in the\n"
    "// Dudu dashboard instead. Merged over js/restaurants.js by applyDuduOverlay() in app.js.\n"
)


def today() -> str:
    return dt.date.today().isoformat()


# ------------------------------------------------------------------ restaurants


def load_restaurants() -> list[dict[str, Any]]:
    """Parse `var restaurants = [...]` from js/restaurants.js (a JS literal, read with json5)."""
    src = RESTAURANTS_JS.read_text(encoding="utf-8")
    start = src.index("[")
    end = src.rstrip().rstrip(";").rindex("]") + 1
    data = json5.loads(src[start:end])
    for r in data:
        r.setdefault("region", "ave")
    return data


def restaurant_index() -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in load_restaurants()}


# ------------------------------------------------------------------ overlay


def load_overlay() -> dict[str, dict[str, Any]]:
    if not OVERLAY_JS.exists():
        return {}
    src = OVERLAY_JS.read_text(encoding="utf-8")
    start = src.index("{")
    end = src.rstrip().rstrip(";").rindex("}") + 1
    return json.loads(src[start:end])


def save_overlay(overlay: dict[str, dict[str, Any]]) -> None:
    body = json.dumps(overlay, ensure_ascii=False, indent=2, sort_keys=True)
    atomic_write(OVERLAY_JS, OVERLAY_HEADER + "var duduUpdates = " + body + ";\n")


def apply_to_overlay(restaurant_id: str, field: str, value: Any, sources: list[dict]) -> None:
    """Write one approved field into the overlay and stamp it as verified today."""
    overlay = load_overlay()
    entry = overlay.setdefault(restaurant_id, {})
    if value is None or value == [] or value == "":
        entry.pop(field, None)
    else:
        entry[field] = value
    entry["verifiedAt"] = today()
    known = {s.get("url") for s in entry.get("sources", [])}
    entry["sources"] = entry.get("sources", []) + [
        s for s in sources if s.get("url") and s.get("url") not in known
    ]
    save_overlay(overlay)


CONTENT_FIELDS = ("status", "hours", "holidayHours", "specials", "deals", "events", "reviewSummary", "location")


def entry_snapshot(restaurant_id: str, field: str) -> dict[str, Any]:
    """What one overlay field looked like before an approval, so it can be undone exactly."""
    entry = load_overlay().get(restaurant_id)
    return {
        "entryExisted": entry is not None,
        "fieldExisted": entry is not None and field in entry,
        "value": (entry or {}).get(field),
        "verifiedAt": (entry or {}).get("verifiedAt"),
        "sources": [s.get("url") for s in (entry or {}).get("sources", [])],
    }


KEEP = object()  # undo_field: leave verifiedAt as it is


def undo_field(
    restaurant_id: str,
    field: str,
    before: dict[str, Any],
    applied: Any,
    remove_sources: list[str] | None = None,
    verified_at: Any = KEEP,
) -> bool:
    """Put one field back as it was before an approval.

    Refuses (ValueError) if the field changed after that approval, so undoing an old
    approval can never wipe out a newer one. Returns True if the overlay file changed.
    """
    overlay = load_overlay()
    entry = overlay.get(restaurant_id)
    now = (entry or {}).get(field)
    expected = None if applied in (None, [], "") else applied
    previous = before.get("value") if before.get("fieldExisted") else None
    if now != expected:
        if now == previous:
            return False  # the field is already back as it was (e.g. edited by hand): nothing to restore
        raise ValueError("this field changed after that approval; undo the later change first")
    if before.get("fieldExisted"):
        overlay.setdefault(restaurant_id, {})[field] = before.get("value")
    elif entry is not None:
        entry.pop(field, None)
    entry = overlay.get(restaurant_id)
    if entry is not None:
        if remove_sources:
            entry["sources"] = [s for s in entry.get("sources", []) if s.get("url") not in remove_sources]
        if verified_at is not KEEP:
            if verified_at:
                entry["verifiedAt"] = verified_at
            else:
                entry.pop("verifiedAt", None)
        if not before.get("entryExisted", True) and not any(k in entry for k in CONTENT_FIELDS):
            overlay.pop(restaurant_id, None)  # the approval created this entry: remove it again
    before_text = OVERLAY_JS.read_text(encoding="utf-8") if OVERLAY_JS.exists() else ""
    save_overlay(overlay)
    return OVERLAY_JS.read_text(encoding="utf-8") != before_text


LIST_KEYS = {"holidayHours": "date", "deals": "text", "events": "text", "specials": None}


def merged_value(field: str, current: Any, new: Any) -> Any:
    """What the overlay should hold after approving `new` for a field.

    The approved value replaces what the site showed (the dashboard shows both side by
    side, so what you approve is what goes live). For list fields, items whose date has
    already passed are dropped, and an empty list clears the field.
    """
    if field not in LIST_KEYS or not isinstance(new, list):
        return new
    now = today()
    items = list(new)
    if field == "holidayHours":
        items = sorted((h for h in items if h.get("date", "") >= now), key=lambda h: h["date"])
    elif field == "deals":
        items = [d for d in items if not d.get("until") or d["until"] >= now]
    elif field == "events":
        items = [e for e in items if not e.get("date") or e["date"] >= now]
    return items


def mark_verified(restaurant_id: str) -> None:
    """Dudu checked this restaurant and found nothing to change: still bump the date."""
    overlay = load_overlay()
    overlay.setdefault(restaurant_id, {})["verifiedAt"] = today()
    save_overlay(overlay)


# ------------------------------------------------------------------ proposals


def load_proposals() -> list[dict[str, Any]]:
    if not PROPOSALS_JSON.exists():
        return []
    return json.loads(PROPOSALS_JSON.read_text(encoding="utf-8"))


def save_proposals(proposals: list[dict[str, Any]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    atomic_write(PROPOSALS_JSON, json.dumps(proposals, ensure_ascii=False, indent=2) + "\n")


OPEN_STATUSES = ("unverified", "pending", "blocked")  # not decided by the owner


def replace_open_proposals(restaurant_id: str, new: list[dict[str, Any]]) -> None:
    """A fresh check of a restaurant supersedes its undecided (and blocked) proposals.

    Approved and rejected ones stay as history.
    """
    kept = [
        p
        for p in load_proposals()
        if not (p["restaurantId"] == restaurant_id and p["status"] in OPEN_STATUSES)
    ]
    save_proposals(kept + new)


def update_proposal(proposal_id: str, **changes: Any) -> dict[str, Any]:
    proposals = load_proposals()
    for p in proposals:
        if p["id"] == proposal_id:
            p.update(changes)
            save_proposals(proposals)
            return p
    raise KeyError(proposal_id)


# ------------------------------------------------------------------ checks log

CHECKS_JSON = DATA_DIR / "checks.json"


def load_checks() -> dict[str, dict[str, Any]]:
    if not CHECKS_JSON.exists():
        return {}
    return json.loads(CHECKS_JSON.read_text(encoding="utf-8"))


def record_check(restaurant_id: str, **fields: Any) -> None:
    """Remember when Dudu last checked a restaurant and what it saw."""
    checks = load_checks()
    checks[restaurant_id] = {"checkedAt": dt.datetime.now().isoformat(timespec="seconds"), **fields}
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    atomic_write(CHECKS_JSON, json.dumps(checks, ensure_ascii=False, indent=2) + "\n")


# ------------------------------------------------------------------ measurements

MEASUREMENTS_JSON = DATA_DIR / "measurements.json"


def load_measurements() -> list[dict[str, Any]]:
    if not MEASUREMENTS_JSON.exists():
        return []
    return json.loads(MEASUREMENTS_JSON.read_text(encoding="utf-8"))


def add_measurement(item: dict[str, Any]) -> dict[str, Any]:
    import uuid

    items = load_measurements()
    item = {"id": uuid.uuid4().hex[:8], **item}
    items.append(item)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    atomic_write(MEASUREMENTS_JSON, json.dumps(items, ensure_ascii=False, indent=2) + "\n")
    return item


def combined_measurements() -> list[dict[str, Any]]:
    """Measurements as shown in the dashboard and report.

    A check and its review may be timed separately: a Dudu row with no decisions (the
    check; any idle time before Stop is dropped, only the agents' working time counts)
    followed by a Dudu row with decisions but no agent time (the review). Those two are
    shown as one row: total = agent time + review time; hands-on = review time.
    """
    items = load_measurements()
    out: list[dict[str, Any]] = []
    pending_check: dict[str, Any] | None = None
    for m in items:
        is_check = m["kind"] == "dudu" and not m.get("total") and m.get("agentSeconds", 0) > 0
        is_review = m["kind"] == "dudu" and m.get("total") and not m.get("agentSeconds")
        if is_check:
            if pending_check:
                out.append(pending_check)
            pending_check = m
            continue
        if is_review and pending_check:
            a, b = pending_check, m
            out.append({
                **b,
                "id": f"{a['id']}+{b['id']}",
                "seconds": a["agentSeconds"] + b["seconds"],
                "agentSeconds": a["agentSeconds"],
                "handsOnSeconds": b["seconds"],
                "restaurants": a["restaurants"],
                "names": a.get("names", []),
                "blocked": a.get("blocked", 0) + b.get("blocked", 0),
                "startedAt": a["startedAt"],
                "note": "check and review timed separately",
                "parts": [a["id"], b["id"]],
            })
            pending_check = None
            continue
        out.append(m)
    if pending_check:
        out.append(pending_check)
    return out


def delete_measurement(mid: str) -> None:
    ids = set(mid.split("+"))  # a combined row deletes both of its parts
    items = [m for m in load_measurements() if m.get("id") not in ids]
    atomic_write(MEASUREMENTS_JSON, json.dumps(items, ensure_ascii=False, indent=2) + "\n")


# ------------------------------------------------------------------ helpers


def atomic_write(path: Path, text: str) -> None:
    """Write via a temp file + rename so the site never sees a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


if __name__ == "__main__":
    rs = load_restaurants()
    by_region: dict[str, int] = {}
    for r in rs:
        by_region[r["region"]] = by_region.get(r["region"], 0) + 1
    print(f"{len(rs)} restaurants {by_region}")
    print(f"overlay entries: {len(load_overlay())}")
    print(f"proposals: {len(load_proposals())}")

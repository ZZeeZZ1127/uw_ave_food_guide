"""Validation hooks: run on every proposal before it can enter the review queue.

Like the harness's hooks, each one sees an event (here: "a proposal is about to be
queued") and can block it. A hook returns a list of problems; any problem blocks the
proposal. Blocked proposals are kept (status "blocked", with the reasons) so the
dashboard can show what Dudu refused and why.

To add a hook: write a function (proposal, ctx) -> list[str] and add it to PRE_QUEUE.
"""

from __future__ import annotations

import datetime as dt
import difflib
import re
from typing import Any, Callable

import schema
import store
from tools import distance_m

HOLIDAY_WINDOW_DAYS = 60
NO_CHANGE = "same as what the site already shows"


URL_IN_TEXT = re.compile(r"https?://[^\s\"'<>\\]+")


def _norm_url(url: str) -> str:
    url = re.sub(r"^https?://", "", (url or "").strip().lower())
    url = re.sub(r"^www\.", "", url)
    return url.rstrip("/")


def check_schema(p: dict, ctx: dict) -> list[str]:
    """The value must have the exact shape the site expects (schema.py)."""
    return [f"format: {e}" for e in schema.validate_field(p["field"], p["proposed"])]


def check_sources(p: dict, ctx: dict) -> list[str]:
    """Every proposal needs a source, and every URL it cites must have appeared, whole,
    in a tool result the researcher received (a search result or a page it read).

    ctx["corpus"] is everything the researcher read (its task and every tool result).
    Code-made proposals (origin "places") cite the Places API reply directly.
    """
    urls = [s.get("url", "") for s in p.get("sources") or [] if s.get("url")]
    if not urls:
        return ["no source url"]
    if p.get("origin") == "places":
        return []
    seen = {_norm_url(u.rstrip(".,;)")) for u in URL_IN_TEXT.findall(ctx.get("corpus", ""))}
    unseen = [u for u in urls if _norm_url(u) not in seen]
    return [f"source never appeared in the research (made up?): {u}" for u in unseen]


def check_dates(p: dict, ctx: dict) -> list[str]:
    """No past holidays, expired deals or past events; holidays at most 60 days ahead."""
    today: dt.date = ctx["today"]
    value = p["proposed"]
    problems = []
    if p["field"] == "holidayHours":
        for h in value or []:
            d = dt.date.fromisoformat(h["date"])
            if d < today:
                problems.append(f"holiday {h['date']} is in the past")
            elif (d - today).days > HOLIDAY_WINDOW_DAYS:
                problems.append(f"holiday {h['date']} is more than {HOLIDAY_WINDOW_DAYS} days away")
    if p["field"] == "deals":
        problems += [f"deal ended {d['until']}" for d in value or [] if d.get("until") and dt.date.fromisoformat(d["until"]) < today]
    if p["field"] == "events":
        problems += [f"event was on {e['date']}" for e in value or [] if e.get("date") and dt.date.fromisoformat(e["date"]) < today]
    return problems


def check_not_already_listed(p: dict, ctx: dict) -> list[str]:
    """A 'new' dish the guide already lists is not news."""
    if p["field"] != "specials":
        return []
    listed = {d.strip() for d in ctx.get("listed_dishes", [])}
    repeats = [s for s in p["proposed"] or [] if s and s.strip() in listed]
    if repeats and len(repeats) == len(p["proposed"]):
        return [f"already in the guide: {'、'.join(repeats)}"]
    return []


def check_changes_something(p: dict, ctx: dict) -> list[str]:
    """A proposal equal to what the site already shows changes nothing."""
    current = p["current"]
    if p["field"] == "holidayHours":  # the site hides past dates by itself
        current = store.upcoming(current)
    return [NO_CHANGE] if p["proposed"] == current else []


def check_right_place(p: dict, ctx: dict) -> list[str]:
    """Google's data counts only if the place it returned is this restaurant (match.py)."""
    if p.get("origin") == "places" and ctx.get("mismatch"):
        return [ctx["mismatch"]]
    return []


def _squash(text: Any) -> str:
    return re.sub(r"[\W_]+", "", str(text or "")).lower()


def _same_wording(a: str, b: str) -> bool:
    """Nearly the same sentence. Different numbers always count as different."""
    if re.findall(r"\d+", a) != re.findall(r"\d+", b):
        return False
    return difflib.SequenceMatcher(None, _squash(a), _squash(b)).ratio() >= 0.85


def _list_items(field: str, value: Any) -> set[tuple[str, str]]:
    date_key = {"holidayHours": "date", "events": "date", "deals": "until"}.get(field, "")
    return {
        (_squash(i.get("text")), i.get(date_key) or "") if isinstance(i, dict) else (_squash(i), "")
        for i in value or []
    }


def _already_rejected(field: str, proposed: Any, current: Any, rejected: Any) -> bool:
    if field == "location" and isinstance(proposed, dict) and isinstance(rejected, dict):
        same_text = _squash(proposed.get("address")) == _squash(rejected.get("address"))
        return same_text and distance_m(proposed["lat"], proposed["lng"], rejected["lat"], rejected["lng"]) <= 20
    if field == "reviewSummary" and isinstance(proposed, str) and isinstance(rejected, str):
        return _same_wording(proposed, rejected)
    if isinstance(proposed, list) and isinstance(rejected, list):
        new = _list_items(field, proposed) - _list_items(field, current)
        return bool(new) and new <= _list_items(field, rejected)  # nothing beyond what was turned down
    return proposed == rejected


def check_not_rejected(p: dict, ctx: dict) -> list[str]:
    """The owner already said no to this. It stays visible under "blocked", with the date."""
    for old in ctx.get("rejected") or []:
        if old["field"] == p["field"] and _already_rejected(p["field"], p["proposed"], p["current"], old["proposed"]):
            return [f"you rejected this on {(old.get('decidedAt') or old.get('createdAt') or '')[:10]}"]
    return []


PRE_QUEUE: list[Callable[[dict, dict], list[str]]] = [
    check_schema,  # first: the others assume a well-formed value
    check_sources,
    check_dates,
    check_not_already_listed,
    check_changes_something,
    check_right_place,
    check_not_rejected,
]


def run_pre_queue(p: dict, ctx: dict[str, Any]) -> list[str]:
    """Run every pre-queue hook. Stop after a format failure (later hooks need a valid value)."""
    problems: list[str] = []
    for hook in PRE_QUEUE:
        try:
            found = hook(p, ctx)
        except Exception as error:  # a hook that crashes blocks, it does not pass
            found = [f"{hook.__name__} failed: {error}"]
        problems += found
        if hook is check_schema and found:
            break
    return problems

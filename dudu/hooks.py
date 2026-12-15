"""Validation hooks: run on every proposal before it can enter the review queue.

Like the harness's hooks, each one sees an event (here: "a proposal is about to be
queued") and can block it. A hook returns a list of problems; any problem blocks the
proposal. Blocked proposals are kept (status "blocked", with the reasons) so the
dashboard can show what Dudu refused and why.

To add a hook: write a function (proposal, ctx) -> list[str] and add it to PRE_QUEUE.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any, Callable

import schema

HOLIDAY_WINDOW_DAYS = 60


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
    return ["same as what the site already shows"] if p["proposed"] == p["current"] else []


PRE_QUEUE: list[Callable[[dict, dict], list[str]]] = [
    check_schema,  # first: the others assume a well-formed value
    check_sources,
    check_dates,
    check_not_already_listed,
    check_changes_something,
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

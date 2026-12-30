"""The quick check: opening status, weekly hours, this week's holidays and the map pin,
straight from Google Places in plain code.

No model and no course gateway are involved, so it takes about a second per restaurant and
can run on the whole guide often. The full check (researcher.py) starts with the same
findings and then sends an agent to look for deals, events, new dishes and reviews.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import time
import uuid
from typing import Any

import hooks
import hours
import match
import store
from tools import PLACES_FIELDS, QUICK_FIELDS, distance_m, places_search

MOVED_METRES = 40  # a marker further than this from Google's pin gets a location proposal

STATUS_FROM_PLACES = {
    "OPERATIONAL": "open",
    "CLOSED_TEMPORARILY": "temporarily_closed",
    "CLOSED_PERMANENTLY": "permanently_closed",
}



def current_value(r: dict, entry: dict, field: str) -> Any:
    if field == "location":
        loc = entry.get("location") or {}
        return {
            "address": loc.get("address", r.get("address")),
            "dataAddr": loc.get("dataAddr", r.get("dataAddr")),
            "lat": loc.get("lat", r.get("lat")),
            "lng": loc.get("lng", r.get("lng")),
        }
    if field == "status":
        return entry.get("status", "open")
    return entry.get(field)


# ------------------------------------------------------------------ asking Google


def maps_name(r: dict, location: dict) -> str:
    """The name the guide searches Google Maps with (the first part of dataAddr)."""
    return (location.get("dataAddr") or "").partition(",")[0].strip() or r.get("nameEn") or r["name"]


def metres_from_pin(location: dict, place: dict) -> float | None:
    points = (location.get("lat"), location.get("lng"), place.get("lat"), place.get("lng"))
    if not all(isinstance(x, (int, float)) for x in points):
        return None
    return distance_m(*points)


def look_up(r: dict, entry: dict, fields: str = PLACES_FIELDS) -> tuple[dict | None, str | None]:
    """Google's record for this restaurant, and why it may be the wrong one (None = it matches).

    Uses the location the site shows now, so an approved move is searched at its new address.
    Google's first guess changes from one call to the next (Tian Fu / the Tianfu Express next
    door), so the first result that matches is taken, not simply the first result.
    """
    loc = current_value(r, entry, "location")
    query = loc["dataAddr"] or f"{maps_name(r, loc)} {loc['address']}"
    first: tuple[dict | None, str | None] = (None, None)
    for place in places_search(query, loc["lat"], loc["lng"], fields):
        why = match.mismatch(r["name"], loc["address"] or "", query, place, metres_from_pin(loc, place))
        if why is None:
            return place, None
        if first[0] is None:
            first = (place, why)
    return first


def short_address(formatted: str) -> str:
    return formatted.split(",")[0].strip()


def places_findings(r: dict, entry: dict, place: dict | None) -> list[dict]:
    """Status and location straight from Google Places: no model involved."""
    if not place:
        return []
    found = []
    source = [{"label": "Google Maps", "url": place.get("url") or ""}]
    status = STATUS_FROM_PLACES.get(place.get("businessStatus") or "")
    if status and status != current_value(r, entry, "status"):
        found.append(
            {
                "field": "status",
                "value": status,
                "sources": source,
                "evidence": f"Google Maps businessStatus = {place.get('businessStatus')}",
                "confidence": 0.85,
                "origin": "places",
            }
        )
    weekly = hours.weekly_chinese(place.get("regularHours"))
    if weekly and weekly != current_value(r, entry, "hours"):
        found.append(
            {
                "field": "hours",
                "value": weekly,
                "sources": source,
                "evidence": " | ".join(place.get("regularHours") or []),
                "confidence": 0.9,
                "origin": "places",
            }
        )
    today = dt.date.fromisoformat(store.today())
    special = hours.holidays_this_week(place, today)
    shown = {h["date"]: h["text"] for h in store.upcoming(entry.get("holidayHours"))}
    if any(shown.get(h["date"]) != h["text"] for h in special):
        found.append(
            {
                "field": "holidayHours",
                "value": special,
                "sources": source,
                "evidence": "Google Maps lists special hours this week: " + " | ".join(place.get("thisWeekHours") or []),
                "confidence": 0.85,
                "origin": "places",
            }
        )
    cur = current_value(r, entry, "location")
    metres = metres_from_pin(cur, place)
    if metres is not None:
        if metres > MOVED_METRES:
            formatted = (place.get("address") or "").replace(", USA", "")
            found.append(
                {
                    "field": "location",
                    "value": {
                        "address": short_address(formatted) or cur["address"],
                        "dataAddr": f"{maps_name(r, cur)}, {formatted}" if formatted else cur["dataAddr"],
                        "lat": round(place["lat"], 6),
                        "lng": round(place["lng"], 6),
                    },
                    "sources": source,
                    "evidence": f"The map pin is {metres:.0f} m from Google's location ({place.get('address')})",
                    "confidence": 0.9 if metres < 500 else 0.6,
                    "origin": "places",
                }
            )
    return found


# ------------------------------------------------------------------ findings -> proposals


def _unique_sources(sources: list[dict]) -> list[dict]:
    seen, out = set(), []
    for s in sources or []:
        if isinstance(s, dict) and s.get("url") and s["url"] not in seen:
            seen.add(s["url"])
            out.append({"label": s.get("label") or "", "url": s["url"]})
    return out


def to_proposal(r: dict, entry: dict, finding: dict, run_id: str) -> dict:
    return {
        "id": uuid.uuid4().hex[:10],
        "run": run_id,
        "restaurantId": r["id"],
        "restaurant": r["name"] + (f" / {r['nameEn']}" if r.get("nameEn") else ""),
        "region": r["region"],
        "field": finding["field"],
        "current": current_value(r, entry, finding["field"]),
        "proposed": finding.get("value"),
        "sources": _unique_sources(finding.get("sources") or []),
        "evidence": (finding.get("evidence") or "")[:300],
        "confidence": float(finding.get("confidence") or 0),
        "origin": finding.get("origin", "researcher"),
        "status": "unverified",
        "problems": [],
        "createdAt": store.today(),
    }


def make_proposal(r: dict, entry: dict, finding: dict, run_id: str, ctx: dict) -> dict:
    """Turn a finding into a proposal and run the pre-queue hooks on it."""
    p = to_proposal(r, entry, finding, run_id)
    if p["field"] == "holidayHours":  # keep the still-valid dates the site already shows
        p["proposed"] = store.with_upcoming(p["current"], p["proposed"])
    p["problems"] = hooks.run_pre_queue(p, ctx)
    if p["problems"]:
        p["status"] = "blocked"
    elif p["origin"] == "places":
        p["status"] = "pending"  # straight from Google's data: no verifier needed
        p["verifier"] = {"verdict": "supported", "reason": "Taken directly from Google Maps data", "model": "code"}
    return p


def confirmed_by_google(r: dict, entry: dict, place: dict) -> list[str]:
    """The fields on the site that Google's record agrees with right now."""
    same = []
    if entry.get("status") and entry["status"] == STATUS_FROM_PLACES.get(place.get("businessStatus") or ""):
        same.append("status")
    if entry.get("hours") and entry["hours"] == hours.weekly_chinese(place.get("regularHours")):
        same.append("hours")
    if entry.get("location"):
        metres = metres_from_pin(entry["location"], place)
        if metres is not None and metres <= MOVED_METRES:
            same.append("location")
    return same


# ------------------------------------------------------------------ the quick check


async def quick_one(r: dict, run_id: str) -> dict:
    """Check one restaurant against Google only. Store its proposals. Return a short summary."""
    started = time.time()
    place, mismatch, error = None, None, None
    try:
        entry = store.load_overlay().get(r["id"], {})
        place, mismatch = await asyncio.to_thread(look_up, r, entry, QUICK_FIELDS)
        if place is None:
            error = "no match on Google Maps"
    except Exception as error_:  # one failed lookup must not stop the run
        error = f"{type(error_).__name__}: {error_}"

    proposals: list[dict] = []
    if place:
        entry = store.load_overlay().get(r["id"], {})  # may have changed while Google answered
        rejected = store.rejected_for(r["id"])
        ctx = {"today": dt.date.fromisoformat(store.today()), "mismatch": mismatch, "rejected": rejected}
        found = places_findings(r, entry, place)
        if store.has_open_agent_holidays(r["id"]):  # do not queue a second, competing card
            found = [f for f in found if f["field"] != "holidayHours"]
        proposals = [make_proposal(r, entry, f, run_id, ctx) for f in found]
        store.replace_open_places_proposals(r["id"], proposals)
        if not mismatch:
            store.mark_checked(r["id"], confirmed_by_google(r, entry, place))
    result = {
        "seconds": round(time.time() - started, 1),
        "error": error,
        "mismatch": mismatch,
        "proposals": sum(p["status"] != "blocked" for p in proposals),
        "blocked": sum(p["status"] == "blocked" for p in proposals),
    }
    store.record_quick_check(r["id"], run=run_id, mapsUrl=(place or {}).get("url") if not mismatch else None, **result)
    return {"id": r["id"], "name": r["name"], "run": run_id, **result}


async def quick_check(restaurants: list[dict], concurrency: int = 5) -> list[dict]:
    run_id = time.strftime("%Y%m%d-%H%M%S")
    gate = asyncio.Semaphore(concurrency)

    async def guarded(r: dict) -> dict:
        async with gate:
            return await quick_one(r, run_id)

    return await asyncio.gather(*(guarded(r) for r in restaurants))

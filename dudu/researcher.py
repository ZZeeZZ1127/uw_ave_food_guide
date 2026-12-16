"""Dudu's researcher agents: one per restaurant, run in parallel.

Each researcher is the CSE 490 harness's agent loop (harness.answer) with Dudu's system
prompt and Dudu's MCP research server. Status and location are checked in plain code
from Google Places (exact numbers need no model); everything else comes from the agent.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from contextlib import AsyncExitStack
from typing import Any

import datetime as dt

import bridge
from bridge import harness
import hooks
import hours
import schema
import store
from tools import distance_m, places_raw

MOVED_METRES = 40  # a marker further than this from Google's pin gets a location proposal

STATUS_FROM_PLACES = {
    "OPERATIONAL": "open",
    "CLOSED_TEMPORARILY": "temporarily_closed",
    "CLOSED_PERMANENTLY": "permanently_closed",
}

CITY = {"ave": "Seattle", "bellevue": "Bellevue"}

SYSTEM_PROMPT = """You are Dudu's researcher. You check ONE restaurant near the University of Washington for a Chinese-language student food guide, and report what is new or changed, with sources.

Tools: web_search and fetch_page (the open web), xiaohongshu_search and xiaohongshu_read (小红书 notes, search in Chinese), places_lookup (Google Maps; its data is already given to you below, so you rarely need it).

Dudu already handles, from Google Maps in code: open/closed status, address and map position, regular weekly hours, and holiday hours Google lists for this week. Do not report those.

How to work:
1. Read the Google Maps data and "What the site shows now" in the task.
2. Search for: holiday hours or closures in the next 60 days; current deals or student discounts; upcoming events; new or seasonal dishes. Try the English name + city on the web, and the Chinese name + 西雅图 on Xiaohongshu. Open a page with fetch_page when a snippet is not enough.
3. Use at most 8 tool calls in total (at most 3 of them on Xiaohongshu). The tools stop answering after that. Ask for several tools in the same step when they do not depend on each other: each step costs time.
4. Do not search whether the restaurant is open or closed, or for its address or regular hours: Google already gave Dudu those.
5. If a tool returns an error, carry on with the others. When you have enough, or the budget is used up, write the final answer.

Rules you must follow:
- Report a field only if a tool result supports it AND it differs from what the site shows now. Leaving a field out is fine; an empty findings list is a good answer when nothing changed.
- Every finding needs at least one source whose url appeared in a tool result here. Never invent a url, date, price or dish.
- Deals and events: only ones still valid or upcoming. Ignore posts older than 90 days unless they name future dates.
- A source counts only if it is clearly about THIS restaurant at THIS address (search results are often about other places with similar names, or other cities). Skip anything else.
- specials = dishes or drinks on the menu. Free items, discounts, set-price deals and promotions are deals, not specials.
- holidayHours: only dates found on the web or Xiaohongshu (not Google Maps). Give the full list you want shown, including still-valid dates already on the site.
- Report hours only if the task says there is no Google Maps data.
- Write values in Simplified Chinese (keep English names of dishes or places if that is how they are known). Write reviewSummary in your own words; never copy a review's sentences.

Field formats (exact):
- hours: one line, e.g. "周一至周四 11:00–21:00；周五、周六 11:00–22:00；周日休息" (max 120 characters)
- holidayHours: [{"date": "YYYY-MM-DD", "text": "休息" or "11:00–15:00"}] for dates from today up to 60 days ahead
- specials: ["菜名", ...] new or seasonal items, at most 5, each at most 40 characters
- deals: [{"text": "...", "until": "YYYY-MM-DD"}] (leave out "until" if the source gives no end date)
- events: [{"text": "...", "date": "YYYY-MM-DD"}]
- reviewSummary: at most 60 characters, the gist of recent reviews (last 6 months)

Reply with ONLY one JSON object and nothing else:
{"findings": [{"field": "...", "value": ..., "sources": [{"label": "Google Maps", "url": "https://..."}], "evidence": "the words in the source that show it (max 200 characters, any language)", "confidence": 0.0-1.0}],
 "searched": ["what you checked, a few words each"],
 "summary": "one English sentence: what you found"}"""


# ------------------------------------------------------------------ what the site shows


def shown_now(r: dict, entry: dict) -> dict:
    """The live info the site currently shows for this restaurant (overlay fields)."""
    shown = {f: entry.get(f) for f in schema.FIELDS if f not in ("location", "status")}
    return {k: v for k, v in shown.items() if v not in (None, [], "")} or {"(nothing yet)": None}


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


def build_task(r: dict, entry: dict, place: dict | None) -> str:
    dishes = "、".join(d["name"] for d in r.get("dishes", [])) or "(none listed)"
    lines = [
        f"Today is {store.today()}.",
        "",
        "Restaurant:",
        f"- name: {r['name']}" + (f" / {r['nameEn']}" if r.get("nameEn") else ""),
        f"- address: {r.get('dataAddr') or r.get('address')} ({CITY[r['region']]}, WA)",
        f"- type: {r['category']}; tags: {', '.join(r.get('tags', []))}; price: {r.get('price', '')}",
        f"- dishes the guide already lists (not new): {dishes}",
        "",
        "What the site shows now (Dudu's live info):",
        json.dumps(shown_now(r, entry), ensure_ascii=False, indent=1),
        "",
        "Google Maps data (fetched just now; cite its url as the source for reviews):",
        json.dumps(place, ensure_ascii=False, indent=1) if place else "(no Google Maps match)",
    ]
    return "\n".join(lines)


# ------------------------------------------------------------------ code-only checks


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
    if special:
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
    if place.get("lat") is not None and isinstance(cur.get("lat"), (int, float)):
        metres = distance_m(cur["lat"], cur["lng"], place["lat"], place["lng"])
        if metres > MOVED_METRES:
            formatted = (place.get("address") or "").replace(", USA", "")
            found.append(
                {
                    "field": "location",
                    "value": {
                        "address": short_address(formatted) or cur["address"],
                        "dataAddr": f"{r.get('nameEn') or r['name']}, {formatted}" if formatted else cur["dataAddr"],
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


# ------------------------------------------------------------------ the agent


def parse_reply(text: str) -> dict:
    """Pull the JSON object out of the model's reply (tolerates ```json fences)."""
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        raise ValueError(f"no JSON in reply: {(text or '')[:200]}")
    return json.loads(match.group(0))


async def run_agent(task: str) -> tuple[str, str]:
    """One researcher: the harness's agent loop over Dudu's MCP tools.

    Returns its final reply and everything it read (the corpus the source hook checks).
    """
    async with AsyncExitStack() as stack:
        tools, sessions = await harness.start_servers(stack, bridge.MCP_SERVERS)
        context = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": task},
        ]
        reply = await harness.answer(
            context, tools, sessions, bridge.DENY, model=bridge.RESEARCH_MODEL
        )
        corpus = "\n".join(
            m["content"] if isinstance(m.get("content"), str) else json.dumps(m.get("content"))
            for m in context
            if m.get("role") in ("user", "tool")
        )
        return reply, corpus


def _merge_lists(a: list, b: list, key: str) -> list:
    seen, out = set(), []
    for item in a + b:
        k = item.get(key) if isinstance(item, dict) else item
        if k not in seen:
            seen.add(k)
            out.append(item)
    return out


def merge_findings(findings: list[dict]) -> list[dict]:
    """One proposal per field: code and agent findings for the same field are combined."""
    by_field: dict[str, dict] = {}
    keys = {"holidayHours": "date", "deals": "text", "events": "text", "specials": None}
    for f in findings:
        field = f.get("field")
        if field not in by_field:
            by_field[field] = dict(f)
            continue
        old = by_field[field]
        if field in keys and isinstance(old.get("value"), list) and isinstance(f.get("value"), list):
            merged = _merge_lists(old["value"], f["value"], keys[field] or "")
            if field == "holidayHours":
                merged.sort(key=lambda h: h.get("date", ""))
            old["value"] = merged
            old["sources"] = (old.get("sources") or []) + (f.get("sources") or [])
            old["evidence"] = f"{old.get('evidence', '')} || {f.get('evidence', '')}"
            old["confidence"] = min(float(old.get("confidence") or 0), float(f.get("confidence") or 0))
            old["origin"] = "mixed" if old.get("origin") != f.get("origin") else old.get("origin")
        elif float(f.get("confidence") or 0) > float(old.get("confidence") or 0):
            by_field[field] = dict(f)
    return list(by_field.values())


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


async def research_one(r: dict, run_id: str) -> dict:
    """Check one restaurant. Store its proposals. Return a short summary."""
    started = time.time()
    entry = store.load_overlay().get(r["id"], {})
    try:
        place = await asyncio.to_thread(
            places_raw, r.get("dataAddr") or f"{r.get('nameEn') or r['name']} {r['address']}", r.get("lat"), r.get("lng")
        )
    except Exception as error:  # carry on without Places; the agent can still search
        place, places_error = None, str(error)
    else:
        places_error = None

    findings = places_findings(r, entry, place)
    summary, searched, error, corpus = "", [], places_error, ""
    try:
        text, corpus = await run_agent(build_task(r, entry, place))
        reply = parse_reply(text)
        summary, searched = reply.get("summary", ""), reply.get("searched", [])
        for f in reply.get("findings") or []:
            if f.get("field") in ("status", "location") or (f.get("field") == "hours" and place):
                continue  # those come from code only
            findings.append(f)
    except Exception as error_:  # a broken reply loses this restaurant's agent findings only
        error = f"{type(error_).__name__}: {error_}"

    ctx = {
        "corpus": corpus,
        "today": dt.date.fromisoformat(store.today()),
        "listed_dishes": [d["name"] for d in r.get("dishes", [])],
    }
    proposals = []
    listed = {d.strip() for d in ctx["listed_dishes"]}
    for f in merge_findings(findings):
        if f.get("field") == "specials" and isinstance(f.get("value"), list):
            fresh = [d for d in f["value"] if not (isinstance(d, str) and d.strip() in listed)]
            if fresh:  # drop dishes the guide already lists; if none are left, the hook blocks it
                f["value"] = fresh
        if f.get("origin") == "mixed":
            f["origin"] = "researcher"  # the agent's part must pass the source hook
            f["sources"] = [s for s in f["sources"] if s.get("url")]
        p = to_proposal(r, entry, f, run_id)
        p["problems"] = hooks.run_pre_queue(p, ctx)
        if p["problems"]:
            p["status"] = "blocked"
            harness.append_trace("dudu_hook_blocked", restaurant=r["id"], field=p["field"], problems=p["problems"])
        elif p["origin"] == "places":
            p["status"] = "pending"  # straight from Google's data: no verifier needed
            p["verifier"] = {"verdict": "supported", "reason": "Taken directly from Google Maps data", "model": "code"}
        proposals.append(p)
    store.replace_open_proposals(r["id"], proposals)
    seconds = round(time.time() - started, 1)
    store.record_check(
        r["id"], run=run_id, seconds=seconds,
        proposals=sum(p["status"] != "blocked" for p in proposals),
        blocked=sum(p["status"] == "blocked" for p in proposals),
        summary=summary, searched=searched, error=error, place=place,
    )
    return {
        "id": r["id"], "name": r["name"], "seconds": seconds, "error": error,
        "proposals": sum(p["status"] != "blocked" for p in proposals),
        "blocked": sum(p["status"] == "blocked" for p in proposals),
        "run": run_id,
    }


async def research(restaurants: list[dict], concurrency: int = 3) -> list[dict]:
    """Run one researcher per restaurant, `concurrency` at a time."""
    run_id = time.strftime("%Y%m%d-%H%M%S")
    harness.AGENT["name"] = "dudu-researcher"
    gate = asyncio.Semaphore(concurrency)

    async def guarded(r: dict) -> dict:
        async with gate:
            result = await research_one(r, run_id)
            print(f"[dudu] {r['name']}: {result['proposals']} proposals, {result['blocked']} blocked by hooks, {result['seconds']}s"
                  + (f" (error: {result['error']})" if result["error"] else ""), flush=True)
            return result

    return await asyncio.gather(*(guarded(r) for r in restaurants))

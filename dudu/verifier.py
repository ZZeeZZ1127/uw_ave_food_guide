"""Dudu's verifier agent: a second agent, on a stronger model, that re-opens the sources
behind each researcher proposal and decides whether they really support it.

It runs on the same harness loop and MCP tools as the researcher, but with its own
system prompt and model (DUDU_VERIFY_MODEL). It judges one restaurant's proposals at a time.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
from contextlib import AsyncExitStack

import bridge
from bridge import harness
import hooks
import store
from quick import current_value
from researcher import parse_reply

VERIFY_PROMPT = """You are Dudu's verifier. A researcher agent proposed updates for one restaurant in a Chinese-language UW student food guide. Your job is to catch mistakes before the owner sees them. Be strict.

For each proposal:
1. Open its sources: fetch_page for web pages, xiaohongshu_read for Xiaohongshu links. Google Maps data (including reviews) is given in the task, so do not fetch Google Maps links.
2. Decide:
   - "supported": a source clearly about THIS restaurant (same name and address/area) states it, and it is current as of today.
   - "partly": mostly right but needs a fix (wrong field, wrong date, overstated wording, an item to drop). Give the corrected value in fixedValue, and fixedField if it belongs in another field.
   - "unsupported": no source states it, the source is about another place, or it is outdated.
3. Time-limited offers: a deal with no end date counts as current only if its source is from the last 30 days or says it is ongoing. Offers tied to an event (餐厅周 / Restaurant Week, a holiday, a grand opening) end when the event ends: if that date has passed, it is "unsupported".
4. Field meanings: specials = dishes or drinks on the menu; deals = discounts, free items, promotions; events = dated happenings; holidayHours = changed hours on specific dates; reviewSummary = an honest gist of recent reviews (it must not be copied from a review).

5. holidayHours: dates already in "site shows now" were approved earlier and are kept on purpose. Judge only the other dates, and do not remove the earlier ones.

Use at most 6 tool calls in total. Values must keep the exact formats they already have (Simplified Chinese text, dates as YYYY-MM-DD).

Reply with ONLY one JSON object:
{"verdicts": [{"id": "<proposal id>", "verdict": "supported" | "partly" | "unsupported", "reason": "one short English sentence", "fixedValue": <optional>, "fixedField": "<optional>"}]}"""

CONFIDENCE_FACTOR = {"supported": 1.0, "partly": 0.75, "unchecked": 0.6}


def build_task(name: str, place: dict | None, proposals: list[dict]) -> str:
    shown = [
        {
            "id": p["id"],
            "field": p["field"],
            "site shows now": p["current"],
            "proposed": p["proposed"],
            "sources": p["sources"],
            "researcher's evidence": p["evidence"],
        }
        for p in proposals
    ]
    return "\n".join(
        [
            f"Today is {store.today()}.",
            f"Restaurant: {name}",
            "",
            "Google Maps data:",
            json.dumps(place, ensure_ascii=False, indent=1) if place else "(none)",
            "",
            "Proposals to check:",
            json.dumps(shown, ensure_ascii=False, indent=1),
        ]
    )


async def run_verifier(task: str) -> tuple[str, str]:
    async with AsyncExitStack() as stack:
        tools, sessions = await harness.start_servers(stack, bridge.MCP_SERVERS)
        context = [
            {"role": "system", "content": VERIFY_PROMPT},
            {"role": "user", "content": task},
        ]
        reply = await harness.answer(context, tools, sessions, bridge.DENY, model=bridge.VERIFY_MODEL)
        corpus = "\n".join(
            m["content"] if isinstance(m.get("content"), str) else json.dumps(m.get("content"))
            for m in context
            if m.get("role") in ("user", "tool")
        )
        return reply, corpus


def apply_verdict(p: dict, v: dict | None, ctx: dict) -> dict:
    """Turn the verifier's verdict into the proposal's new status (re-running the hooks on a fix)."""
    if v is None:
        verdict = {"verdict": "unchecked", "reason": "the verifier gave no verdict", "model": bridge.VERIFY_MODEL}
        return {"status": "pending", "verifier": verdict, "confidence": round(p["confidence"] * 0.6, 2)}
    verdict = v.get("verdict")
    record = {"verdict": verdict, "reason": v.get("reason", ""), "model": bridge.VERIFY_MODEL}
    if verdict == "unsupported":
        return {"status": "blocked", "verifier": record, "problems": [f"verifier: {record['reason']}"]}
    changes: dict = {"status": "pending", "verifier": record}
    if verdict == "partly" and ("fixedValue" in v or "fixedField" in v):
        fixed = dict(p)
        fixed["field"] = v.get("fixedField") or p["field"]
        fixed["proposed"] = v.get("fixedValue", p["proposed"])
        if fixed["field"] != p["field"]:  # moved to another field: compare against that field
            fixed["current"] = current_value(ctx["restaurant"], ctx["entry"], fixed["field"])
        if fixed["field"] == "holidayHours":  # a fix must not drop the dates already on the site
            fixed["proposed"] = store.with_upcoming(fixed["current"], fixed["proposed"])
        problems = hooks.run_pre_queue(fixed, ctx)
        if problems:  # a fix that breaks the rules is not applied; keep the original, flagged
            record["reason"] += f" (fix not applied: {'; '.join(problems)})"
        else:
            changes.update(
                field=fixed["field"],
                current=fixed["current"],
                proposed=fixed["proposed"],
                originalProposed={"field": p["field"], "value": p["proposed"]},
            )
    factor = CONFIDENCE_FACTOR.get(verdict, 0.6)
    changes["confidence"] = round(p["confidence"] * factor, 2)
    return changes


async def verify_restaurant(restaurant_id: str) -> dict:
    proposals = [
        p for p in store.load_proposals()
        if p["restaurantId"] == restaurant_id and p["status"] == "unverified"
    ]
    if not proposals:
        return {"id": restaurant_id, "checked": 0, "blocked": 0}
    check = store.load_checks().get(restaurant_id, {})
    place = check.get("place")
    r = store.restaurant_index().get(restaurant_id, {})
    verdicts, corpus, error = {}, "", None
    try:
        text, corpus = await run_verifier(build_task(proposals[0]["restaurant"], place, proposals))
        for v in parse_reply(text).get("verdicts") or []:
            verdicts[v.get("id")] = v
    except Exception as error_:
        error = f"{type(error_).__name__}: {error_}"
    # The research corpus plus what the verifier read: a fix may cite either.
    ctx = {
        "corpus": corpus + json.dumps(place or {}, ensure_ascii=False)
        + " ".join(s.get("url", "") for p in proposals for s in p["sources"]),
        "today": dt.date.fromisoformat(store.today()),
        "listed_dishes": [d["name"] for d in r.get("dishes", [])],
        "restaurant": r,
        "entry": store.load_overlay().get(restaurant_id, {}),
        "rejected": store.rejected_for(restaurant_id),
    }
    blocked = 0
    for p in proposals:
        changes = apply_verdict(p, verdicts.get(p["id"]), ctx)
        blocked += changes.get("status") == "blocked"
        store.update_proposal(p["id"], **changes)
    harness.append_trace("dudu_verified", restaurant=restaurant_id, verdicts=verdicts, error=error)
    return {"id": restaurant_id, "checked": len(proposals), "blocked": blocked, "error": error}


async def verify(restaurant_ids: list[str] | None = None, concurrency: int = 3) -> list[dict]:
    """Verify every unverified proposal (optionally only for some restaurants)."""
    harness.AGENT["name"] = "dudu-verifier"
    ids = sorted({
        p["restaurantId"] for p in store.load_proposals()
        if p["status"] == "unverified" and (restaurant_ids is None or p["restaurantId"] in restaurant_ids)
    })
    gate = asyncio.Semaphore(concurrency)

    async def guarded(rid: str) -> dict:
        async with gate:
            result = await verify_restaurant(rid)
            print(f"[dudu] verified {rid}: {result['checked']} checked, {result['blocked']} blocked"
                  + (f" (error: {result['error']})" if result.get("error") else ""), flush=True)
            return result

    return await asyncio.gather(*(guarded(i) for i in ids))

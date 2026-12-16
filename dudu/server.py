"""Dudu's review dashboard: a local web app (only on this computer, port 8765).

    .venv/bin/python server.py        then open http://127.0.0.1:8765

It runs research + verification in the background, streams what the agents are doing,
lets you approve / edit / reject each proposal, previews the site, and publishes
(git commit + push of js/dudu-updates.js, which Vercel deploys).
"""

from __future__ import annotations

import asyncio
import collections
import contextvars
import datetime as dt
import subprocess
import time
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import bridge  # loads .env and the harness
from bridge import harness
import researcher
import schema
import store
import verifier

PORT = 8765
DASHBOARD = Path(__file__).resolve().parent / "dashboard"
SITE_FILES = ["index.html", "js/app.js", "js/restaurants.js", "css/styles.css"]
OVERLAY_REL = "js/dudu-updates.js"

app = FastAPI(title="Dudu")

# ------------------------------------------------------------------ live run state

CURRENT: contextvars.ContextVar[tuple[str, str] | None] = contextvars.ContextVar("current", default=None)
RUN: dict[str, Any] = {"active": False, "id": None, "started": None, "ended": None, "items": {}}
RUN_HISTORY: list[tuple[float, float]] = []  # (started, ended) of finished runs, for measurements
FEED: collections.deque = collections.deque(maxlen=300)
_feed_seq = 0


def feed(restaurant_id: str | None, stage: str, text: str) -> None:
    global _feed_seq
    _feed_seq += 1
    FEED.append({"seq": _feed_seq, "t": time.time(), "restaurant": restaurant_id, "stage": stage, "text": text})


_original_trace = harness.append_trace


def tapped_trace(kind: str, **fields: Any) -> None:
    """Every harness trace event also feeds the dashboard's live activity panel."""
    _original_trace(kind, **fields)
    who = CURRENT.get()
    rid, stage = who if who else (fields.get("restaurant"), "")
    if kind == "tool_call":
        args = fields.get("arguments") or {}
        first = next(iter(args.values()), "") if isinstance(args, dict) else ""
        feed(rid, stage, f"{fields.get('name')}  {str(first)[:90]}")
    elif kind == "dudu_hook_blocked":
        feed(rid, "hook", f"blocked {fields.get('field')}: {(fields.get('problems') or [''])[0][:100]}")


harness.append_trace = tapped_trace
researcher.harness.append_trace = tapped_trace


async def check_one(r: dict, run_id: str, gate: asyncio.Semaphore) -> None:
    item = RUN["items"][r["id"]]
    async with gate:
        try:
            CURRENT.set((r["id"], "research"))
            item["state"] = "researching"
            feed(r["id"], "research", "researcher started")
            result = await researcher.research_one(r, run_id)
            item.update(seconds=result["seconds"], error=result["error"])
            CURRENT.set((r["id"], "verify"))
            item["state"] = "verifying"
            feed(r["id"], "verify", "verifier started")
            await verifier.verify_restaurant(r["id"])
            mine = [p for p in store.load_proposals() if p["restaurantId"] == r["id"] and p["run"] == run_id]
            item.update(
                state="done",
                pending=sum(p["status"] == "pending" for p in mine),
                blocked=sum(p["status"] == "blocked" for p in mine),
            )
            feed(r["id"], "done", f"{item['pending']} to review, {item['blocked']} blocked")
        except Exception as error:  # one restaurant failing must not stop the run
            item.update(state="error", error=f"{type(error).__name__}: {error}")
            feed(r["id"], "error", item["error"][:120])


async def run_checks(ids: list[str], concurrency: int) -> None:
    index = store.restaurant_index()
    run_id = time.strftime("%Y%m%d-%H%M%S")
    RUN.update(active=True, id=run_id, started=time.time(), ended=None,
               items={i: {"name": index[i]["name"], "state": "queued"} for i in ids})
    gate = asyncio.Semaphore(concurrency)
    try:
        await asyncio.gather(*(check_one(index[i], run_id, gate) for i in ids))
    finally:
        RUN.update(active=False, ended=time.time())
        RUN_HISTORY.append((RUN["started"], RUN["ended"]))


# ------------------------------------------------------------------ API


@app.get("/api/state")
def state() -> dict:
    checks = store.load_checks()
    overlay = store.load_overlay()
    restaurants = [
        {
            "id": r["id"], "name": r["name"], "nameEn": r.get("nameEn"), "region": r["region"],
            "category": r["category"], "address": r.get("address"),
            "check": {k: v for k, v in (checks.get(r["id"]) or {}).items() if k != "place"} or None,
            "mapsUrl": ((checks.get(r["id"]) or {}).get("place") or {}).get("url"),
            "verifiedAt": (overlay.get(r["id"]) or {}).get("verifiedAt"),
        }
        for r in store.load_restaurants()
    ]
    return {
        "today": store.today(),
        "fields": schema.FIELDS,
        "restaurants": restaurants,
        "proposals": store.load_proposals(),
        "models": {"research": bridge.RESEARCH_MODEL, "verify": bridge.VERIFY_MODEL},
    }


@app.get("/api/run")
def run_status(after: int = 0) -> dict:
    return {**RUN, "feed": [f for f in FEED if f["seq"] > after]}


@app.post("/api/research")
async def start_research(body: dict = Body(...)) -> dict:
    if RUN["active"]:
        raise HTTPException(409, "a check is already running")
    ids = [i for i in body.get("ids", []) if i in store.restaurant_index()]
    if not ids:
        raise HTTPException(400, "no known restaurant ids")
    concurrency = max(1, min(int(body.get("concurrency", 3)), 6))
    asyncio.get_running_loop().create_task(run_checks(ids, concurrency))
    return {"started": len(ids)}


def _find(pid: str) -> dict:
    for p in store.load_proposals():
        if p["id"] == pid:
            return p
    raise HTTPException(404, "no such proposal")


# approve / reject / publish run on the event loop (async def), like the research
# tasks, so their read-modify-write of proposals.json never interleaves with a check.
@app.post("/api/proposals/{pid}/approve")
async def approve(pid: str, body: dict = Body(default={})) -> dict:
    p = _find(pid)
    if p["status"] in ("approved", "rejected"):
        raise HTTPException(409, f"already {p['status']}")
    value = body["value"] if "value" in body else p["proposed"]
    problems = schema.validate_field(p["field"], value)
    if problems:
        raise HTTPException(400, "; ".join(problems))
    current = store.load_overlay().get(p["restaurantId"], {}).get(p["field"])
    final = store.merged_value(p["field"], current, value)
    before = store.entry_snapshot(p["restaurantId"], p["field"])  # kept for Undo
    store.apply_to_overlay(p["restaurantId"], p["field"], final, p.get("sources") or [])
    return store.update_proposal(
        pid, status="approved", decidedAt=dt.datetime.now().isoformat(timespec="seconds"),
        approvedValue=value, edited="value" in body and value != p["proposed"],
        overrodeBlock=p["status"] == "blocked",  # the owner approved something Dudu had blocked
        before=before, appliedValue=final,
    )


@app.post("/api/proposals/{pid}/undo")
async def undo(pid: str) -> dict:
    """Take back one approval or rejection: the field goes back exactly as it was and the
    proposal returns to review. If the change was already published, Publish takes it
    off the live site again."""
    p = _find(pid)
    if p["status"] not in ("approved", "rejected"):
        raise HTTPException(409, "only an approved or rejected proposal can be undone")
    needs_publish = False
    if p["status"] == "approved":
        # Approvals made before Undo existed have no snapshot: fall back to the value the
        # card showed as "on the site now".
        before = p.get("before") or {
            "entryExisted": True,
            "fieldExisted": p.get("current") not in (None, [], ""),
            "value": p.get("current"),
        }
        applied = p.get("appliedValue", p.get("approvedValue"))
        # Also take back what this approval added around the field: its source links (unless
        # another approval of this restaurant still cites them) and today's "verified" date
        # (unless a later approval set it). Old approvals without a snapshot keep both.
        others = [q for q in store.load_proposals()
                  if q["restaurantId"] == p["restaurantId"] and q["id"] != pid and q["status"] == "approved"]
        remove, verified = [], store.KEEP
        if "sources" in before:
            cited = {s.get("url") for q in others for s in q.get("sources") or []}
            remove = [s.get("url") for s in p.get("sources") or []
                      if s.get("url") not in before["sources"] and s.get("url") not in cited]
            if not any((q.get("decidedAt") or "") >= (p.get("decidedAt") or "") for q in others):
                verified = before.get("verifiedAt")
        try:
            changed = store.undo_field(p["restaurantId"], p["field"], before, applied, remove, verified)
        except ValueError as error:
            raise HTTPException(409, str(error))
        # Only a change that was live and that this undo actually reverted needs a Publish.
        needs_publish = changed and bool(p.get("publishedAt") or p.get("revertPending"))
    back = "blocked" if p.get("overrodeBlock") else "pending"
    proposal = store.update_proposal(
        pid, status=back, decidedAt=None, approvedValue=None, appliedValue=None, before=None,
        edited=None, overrodeBlock=None, publishedAt=None, revertPending=needs_publish,
        undoneAt=dt.datetime.now().isoformat(timespec="seconds"),
    )
    return {"proposal": proposal, "needsPublish": needs_publish}


@app.post("/api/proposals/{pid}/reject")
async def reject(pid: str) -> dict:
    p = _find(pid)
    if p["status"] in ("approved", "rejected"):
        raise HTTPException(409, f"already {p['status']}")
    return store.update_proposal(pid, status="rejected", decidedAt=dt.datetime.now().isoformat(timespec="seconds"))


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=store.SITE_DIR, capture_output=True, text=True, timeout=60)


@app.get("/api/publish")
def publish_status() -> dict:
    changed = bool(git("status", "--porcelain", "--", OVERLAY_REL).stdout.strip())
    dirty = [f for f in SITE_FILES if git("status", "--porcelain", "--", f).stdout.strip()]
    proposals = store.load_proposals()
    unpublished = [p for p in proposals if p["status"] == "approved" and not p.get("publishedAt")]
    unpublished += [p for p in proposals if p.get("revertPending")]  # undone after publishing
    ahead = git("rev-list", "--count", "@{u}..HEAD")  # committed but not pushed (e.g. a push failed)
    unpushed = int(ahead.stdout.strip() or 0) if ahead.returncode == 0 else 0
    return {
        "changed": changed or unpushed > 0,
        "uncommitted": changed,
        "unpushed": unpushed,
        "otherDirty": dirty,
        "restaurants": sorted({p["restaurant"] for p in unpublished}),
        "approvals": len(unpublished),
    }


@app.post("/api/publish")
async def publish() -> dict:
    status = await asyncio.to_thread(publish_status)
    if status["otherDirty"]:
        raise HTTPException(409, "commit your own site changes first: " + ", ".join(status["otherDirty"]))
    if not status["changed"]:
        raise HTTPException(400, "nothing new to publish")
    names = status["restaurants"]
    steps = []
    if status["uncommitted"]:
        message = f"Dudu: update live info for {len(names)} restaurant(s)\n\n" + "\n".join(f"- {n}" for n in names)
        for args in (("add", "--", OVERLAY_REL), ("commit", "-m", message, "--", OVERLAY_REL)):
            steps.append(await asyncio.to_thread(git, *args))
            if steps[-1].returncode != 0:
                break
    if all(s.returncode == 0 for s in steps):
        steps.append(await asyncio.to_thread(git, "push"))
    log = "\n".join((s.stdout + s.stderr).strip() for s in steps)
    if any(s.returncode != 0 for s in steps):
        raise HTTPException(500, log[-800:])
    stamp = dt.datetime.now().isoformat(timespec="seconds")
    proposals = store.load_proposals()
    for p in proposals:
        if p["status"] == "approved" and not p.get("publishedAt"):
            p["publishedAt"] = stamp
        p.pop("revertPending", None)
    store.save_proposals(proposals)
    return {"published": len(names), "log": log[-800:]}


# ------------------------------------------------------------------ measurements
#
# For the report: time Dudu doing a batch (check + your review) and compare it with the
# same batch done by hand or with a general chat assistant.

MEASURE: dict[str, Any] = {"active": False, "startedAt": None}


def _ts(iso: str | None) -> float | None:
    try:
        return dt.datetime.fromisoformat(iso).timestamp() if iso else None
    except ValueError:
        return None


def _overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


@app.get("/api/measurements")
def measurements() -> dict:
    return {**MEASURE, "now": time.time(), "items": store.combined_measurements()}


@app.post("/api/measure/start")
def measure_start() -> dict:
    if MEASURE["active"]:
        raise HTTPException(409, "already timing")
    MEASURE.update(active=True, startedAt=time.time())
    return MEASURE


@app.post("/api/measure/stop")
def measure_stop() -> dict:
    if not MEASURE["active"]:
        raise HTTPException(409, "not timing")
    start, end = MEASURE["startedAt"], time.time()
    MEASURE.update(active=False, startedAt=None)
    runs = RUN_HISTORY + ([(RUN["started"], end)] if RUN["active"] else [])
    agent = sum(_overlap(start, end, a, b) for a, b in runs)
    index = store.restaurant_index()
    checked = [rid for rid, c in store.load_checks().items() if start <= (_ts(c.get("checkedAt")) or 0) <= end]
    decided = [p for p in store.load_proposals() if start <= (_ts(p.get("decidedAt")) or 0) <= end]
    in_window_runs = {c.get("run") for rid, c in store.load_checks().items() if rid in checked}
    blocked = [p for p in store.load_proposals() if p["status"] == "blocked" and p.get("run") in in_window_runs]
    approved = [p for p in decided if p["status"] == "approved"]
    item = {
        "kind": "dudu",
        "label": "Dudu",
        "startedAt": dt.datetime.fromtimestamp(start).isoformat(timespec="seconds"),
        "seconds": round(end - start),
        "agentSeconds": round(agent),
        "handsOnSeconds": round(max(0.0, end - start - agent)),
        "restaurants": len(checked),
        "names": [index[r]["name"] for r in checked if r in index],
        "approved": sum(not p.get("edited") for p in approved),
        "edited": sum(bool(p.get("edited")) for p in approved),
        "rejected": sum(p["status"] == "rejected" for p in decided),
        "blocked": len(blocked),
    }
    reviewed = item["approved"] + item["edited"] + item["rejected"]
    if reviewed:
        item["correct"], item["total"] = item["approved"], reviewed
    return store.add_measurement(item)


@app.post("/api/measurements")
def add_measurement(body: dict = Body(...)) -> dict:
    kind = body.get("kind")
    if kind not in ("manual", "chat"):
        raise HTTPException(400, "kind must be manual or chat")
    try:
        item = {
            "kind": kind,
            "label": str(body.get("label") or ("By hand" if kind == "manual" else "General chat")),
            "restaurants": int(body["restaurants"]),
            "seconds": int(body["seconds"]),
            "note": str(body.get("note") or "")[:200],
        }
        if body.get("total") not in (None, ""):
            item["total"] = int(body["total"])
            item["correct"] = int(body.get("correct") or 0)
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "restaurants and seconds must be numbers")
    if item["restaurants"] < 1 or item["seconds"] < 1:
        raise HTTPException(400, "restaurants and time must be more than 0")
    item["startedAt"] = dt.datetime.now().isoformat(timespec="seconds")
    return store.add_measurement(item)


@app.delete("/api/measurements/{mid}")
def delete_measurement(mid: str) -> dict:
    store.delete_measurement(mid)
    return {"deleted": mid}


# ------------------------------------------------------------------ pages

# Only the site's public files are served (never dudu/ or .env).
app.mount("/site/js", StaticFiles(directory=store.SITE_DIR / "js"), name="site-js")
app.mount("/site/css", StaticFiles(directory=store.SITE_DIR / "css"), name="site-css")


@app.get("/site/")
def site_preview() -> FileResponse:
    return FileResponse(store.SITE_DIR / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/")
def index() -> FileResponse:
    return FileResponse(DASHBOARD / "index.html")


if __name__ == "__main__":
    print(f"[dudu] dashboard on http://127.0.0.1:{PORT}  (research model {bridge.RESEARCH_MODEL}, "
          f"verifier {bridge.VERIFY_MODEL})")
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")

"""Dudu's research tools. Each returns a JSON string the model can read.

They are served to the agents by mcp_server.py (MCP over stdio), and the docstrings
are what the model reads to decide when to call each one.

Keys come from dudu/.env: GOOGLE_PLACES_API_KEY, TAVILY_API_KEY.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

HTTP_TIMEOUT = 30
PAGE_CHARS = 6000

PLACES_FIELDS = ",".join(
    [
        "places.id",
        "places.displayName",
        "places.formattedAddress",
        "places.location",
        "places.businessStatus",
        "places.regularOpeningHours.weekdayDescriptions",
        "places.currentOpeningHours.weekdayDescriptions",
        "places.currentOpeningHours.specialDays",
        "places.googleMapsUri",
        "places.websiteUri",
        "places.rating",
        "places.userRatingCount",
        "places.reviews",
    ]
)
# The quick check needs no ratings or reviews (Google bills those at a higher rate).
QUICK_FIELDS = ",".join(
    f for f in PLACES_FIELDS.split(",")
    if f not in ("places.rating", "places.userRatingCount", "places.reviews", "places.websiteUri")
)


def _post(url: str, payload: dict, headers: dict) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers},
    )
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as reply:
            return json.loads(reply.read())
    except urllib.error.HTTPError as error:
        body = error.read().decode(errors="replace")[:300]
        raise RuntimeError(f"HTTP {error.code} from {url}: {body}") from error


def _key(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is not set in dudu/.env")
    return value


def _error(error: Exception) -> str:
    return json.dumps({"error": f"{type(error).__name__}: {error}"}, ensure_ascii=False)


def distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in metres."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# ------------------------------------------------------------------ Google Places


def places_search(
    query: str, lat: float | None = None, lng: float | None = None, fields: str = PLACES_FIELDS, limit: int = 5
) -> list[dict]:
    """One Places (New) Text Search. Returns up to `limit` condensed places, Google's best guess first."""
    payload: dict[str, Any] = {"textQuery": query, "maxResultCount": limit, "languageCode": "en"}
    if lat is not None and lng is not None:
        payload["locationBias"] = {
            "circle": {"center": {"latitude": lat, "longitude": lng}, "radius": 2000.0}
        }
    reply = _post(
        "https://places.googleapis.com/v1/places:searchText",
        payload,
        {"X-Goog-Api-Key": _key("GOOGLE_PLACES_API_KEY"), "X-Goog-FieldMask": fields},
    )
    return [_condense(p) for p in reply.get("places") or []]


def _condense(p: dict) -> dict:
    special = []
    for day in (p.get("currentOpeningHours") or {}).get("specialDays") or []:
        d = day.get("date") or {}
        if d:
            special.append(f"{d.get('year'):04d}-{d.get('month'):02d}-{d.get('day'):02d}")
    reviews = []
    for rv in (p.get("reviews") or [])[:5]:
        original = rv.get("originalText") or rv.get("text") or {}
        reviews.append(
            {
                "rating": rv.get("rating"),
                "when": rv.get("relativePublishTimeDescription"),
                "published": (rv.get("publishTime") or "")[:10],
                "text": (original.get("text") or "")[:400],
            }
        )
    loc = p.get("location") or {}
    return {
        "name": (p.get("displayName") or {}).get("text"),
        "address": p.get("formattedAddress"),
        "lat": loc.get("latitude"),
        "lng": loc.get("longitude"),
        "businessStatus": p.get("businessStatus"),
        "regularHours": (p.get("regularOpeningHours") or {}).get("weekdayDescriptions"),
        "thisWeekHours": (p.get("currentOpeningHours") or {}).get("weekdayDescriptions"),
        "specialDaysThisWeek": special,
        "rating": p.get("rating"),
        "ratingCount": p.get("userRatingCount"),
        "reviews": reviews,
        "website": p.get("websiteUri"),
        "url": p.get("googleMapsUri"),
    }


def places_lookup(query: str) -> str:
    """Look a restaurant up on Google Maps (Google Places). Returns its official address,
    coordinates, business status (OPERATIONAL / CLOSED_TEMPORARILY / CLOSED_PERMANENTLY),
    regular weekly hours, this week's hours including any holiday changes, rating,
    up to 5 recent reviews, its website and its Google Maps link (use that link as the source).

    Args:
        query: Restaurant name plus street address and city, e.g. "Red Pepper 4545 University Way NE Seattle"
    """
    try:
        places = places_search(query, limit=1)
        return json.dumps(places[0] if places else {"result": "no match on Google Maps"}, ensure_ascii=False)
    except Exception as error:  # the model reads the error and moves on
        return _error(error)


# ------------------------------------------------------------------ Tavily


def web_search(query: str) -> str:
    """Search the web. Returns up to 6 results, each with title, url, a content snippet
    and (when known) its published date. Good for holiday hours notices, deals, events,
    new menu items and news such as closures. Prefer recent results.

    Args:
        query: What to search for, e.g. "Red Pepper Seattle University Way Christmas hours 2026"
    """
    try:
        reply = _post(
            "https://api.tavily.com/search",
            {"query": query, "max_results": 6, "search_depth": "basic"},
            {"Authorization": f"Bearer {_key('TAVILY_API_KEY')}"},
        )
        results = [
            {
                "title": r.get("title"),
                "url": r.get("url"),
                "published": r.get("published_date"),
                "snippet": (r.get("content") or "")[:500],
            }
            for r in reply.get("results") or []
        ]
        return json.dumps({"results": results}, ensure_ascii=False)
    except Exception as error:
        return _error(error)


def fetch_page(url: str) -> str:
    """Read the text of one web page (a restaurant's own site, an article, a menu page).
    Returns at most 6000 characters of the page's text.

    Args:
        url: Full http(s) address of the page, taken from a search result or Places website
    """
    try:
        reply = _post(
            "https://api.tavily.com/extract",
            {"urls": [url]},
            {"Authorization": f"Bearer {_key('TAVILY_API_KEY')}"},
        )
        results = reply.get("results") or []
        if not results:
            failed = reply.get("failed_results") or [{}]
            return json.dumps({"error": f"could not read page: {failed[0].get('error', 'unknown')}"})
        text = results[0].get("raw_content") or ""
        cut = len(text) > PAGE_CHARS
        return json.dumps(
            {"url": url, "text": text[:PAGE_CHARS], "cut": cut}, ensure_ascii=False
        )
    except Exception as error:
        return _error(error)


# ------------------------------------------------------------------ Xiaohongshu


def _agent_reach() -> str | None:
    return shutil.which("agent-reach") or (
        str(p) if (p := Path.home() / ".local" / "bin" / "agent-reach").exists() else None
    )


# Xiaohongshu answers are cached for a few hours in dudu/data/xhs_cache/ (gitignored):
# each call opens a real browser page and takes 6-9 s, and re-checking a restaurant
# asks the same searches and opens the same notes. DUDU_XHS_CACHE_HOURS=0 turns it off.
XHS_CACHE_DIR = Path(__file__).resolve().parent / "data" / "xhs_cache"
XHS_CACHE_HOURS = float(os.environ.get("DUDU_XHS_CACHE_HOURS") or 12)


def _agent_reach_call(args: list[str], timeout: int = 120) -> dict:
    key = hashlib.sha1(json.dumps(args, ensure_ascii=False).encode()).hexdigest()
    cached = XHS_CACHE_DIR / f"{key}.json"
    if XHS_CACHE_HOURS > 0 and cached.exists():
        if time.time() - cached.stat().st_mtime < XHS_CACHE_HOURS * 3600:
            try:
                return json.loads(cached.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                pass
    reply = _agent_reach_run(args, timeout)
    if XHS_CACHE_HOURS > 0:
        try:  # one file per call: researchers running side by side never clash
            XHS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            tmp = cached.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(reply, ensure_ascii=False), encoding="utf-8")
            tmp.replace(cached)
        except OSError:
            pass
    return reply


def _agent_reach_run(args: list[str], timeout: int) -> dict:
    exe = _agent_reach()
    if not exe:
        raise RuntimeError("agent-reach is not installed on this computer")
    done = subprocess.run(
        [exe, *args], capture_output=True, text=True, timeout=timeout, check=False
    )
    try:
        reply = json.loads(done.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"agent-reach gave no JSON: {(done.stderr or done.stdout)[:300]}")
    if not reply.get("ok"):
        err = reply.get("error") or {}
        raise RuntimeError(f"{err.get('message', 'failed')} ({err.get('hint', '')})")
    return reply


def xiaohongshu_search(query: str) -> str:
    """Search Xiaohongshu (小红书) notes. Chinese students post new dishes, deals,
    queues and recent impressions here. Returns up to 5 notes with title, link,
    author, date and the start of the text. Search in Chinese.

    Args:
        query: Chinese search words, e.g. "西雅图 川宗 新菜" or "UW Ave 火锅 优惠"
    """
    try:
        reply = _agent_reach_call(["xiaohongshu", "search", query, "--limit", "5"])
        notes = []
        for it in reply.get("items") or []:
            raw = it.get("raw") or {}
            note = {
                "title": it.get("title"),
                "url": it.get("url"),
                "author": it.get("author"),
                "published": it.get("published_at"),
                "likes": raw.get("likes"),
            }
            if it.get("text"):
                note["text"] = it["text"][:300]
            notes.append(note)
        return json.dumps(
            {
                "notes": notes,
                "note": "Search shows titles only. Open a promising note with xiaohongshu_read "
                "(pass its url exactly) before reporting anything from it.",
            },
            ensure_ascii=False,
        )
    except Exception as error:
        return _error(error)


def xiaohongshu_read(url: str) -> str:
    """Read one Xiaohongshu note in full. Use the exact link a xiaohongshu_search result gave.

    Args:
        url: The full note link from xiaohongshu_search (it includes xsec_token)
    """
    try:
        reply = _agent_reach_call(["xiaohongshu", "read", url])
        items = reply.get("items") or [{}]
        it = items[0]
        return json.dumps(
            {
                "title": it.get("title"),
                "url": url,
                "published": it.get("published_at"),
                "text": (it.get("text") or "")[:PAGE_CHARS],
            },
            ensure_ascii=False,
        )
    except Exception as error:
        return _error(error)


RESEARCH_TOOLS = [places_lookup, web_search, fetch_page, xiaohongshu_search, xiaohongshu_read]

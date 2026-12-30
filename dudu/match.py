"""Is the place Google Maps returned really the restaurant we asked about?

Text Search always returns its best guess, which can be the shop next door or another
branch. Google's data skips the verifier agent, so this check runs in plain code before
any of it is trusted. Both the name and the address have to match.
"""

from __future__ import annotations

import difflib
import re
import unicodedata

# Words that say nothing about which restaurant it is.
FILLER = {"the", "and", "of", "at", "on", "in", "restaurant", "seattle", "bellevue", "uw", "wa"}
# Words many restaurants share: "Thai Tom" and "Thai Ginger" must not match on "thai".
SHARED = {
    "bar", "bbq", "bento", "bistro", "bowl", "cafe", "chicken", "chinese", "coffee", "cuisine", "dumpling",
    "express", "food", "fried", "grill", "hot", "hotpot", "house", "izakaya", "japanese", "kitchen", "korean",
    "malatang", "matcha", "noodle", "noodles", "pastry", "pho", "place", "pot", "ramen", "seafood", "shop",
    "sichuan", "street", "sushi", "tea", "thai", "tofu", "vietnamese",
}
NEARBY_METRES = 250

CJK = re.compile(r"[\u4e00-\u9fff]+")
UNIT = re.compile(r"(?:#|\b(?:ste|suite|unit|apt|spc)\s*#?\s*)([a-z]?\d*[a-z]?)\b")
STREET = re.compile(r"\b(\d{2,5})[a-z]?\s+(?:(?:n|s|e|w|ne|nw|se|sw)\s+)?([a-z0-9]+)")


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").lower()
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"['’‘`.:]", "", text)


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", _plain(text)) if w not in FILLER]


def same_name(ours: str, google: str) -> bool:
    ours_zh, google_zh = "".join(CJK.findall(ours or "")), "".join(CJK.findall(google or ""))
    if min(len(ours_zh), len(google_zh)) >= 2 and (ours_zh in google_zh or google_zh in ours_zh):
        return True
    a, b = _words(ours), _words(google)
    if not a or not b:
        return False
    joined_a, joined_b = "".join(a), "".join(b)
    if joined_a == joined_b:
        return True
    shorter, longer = sorted((a, b), key=lambda words: len("".join(words)))
    if len("".join(shorter)) >= 4 and set(shorter) - SHARED and "".join(shorter) in "".join(longer):
        return True
    shared = set(a) & set(b)
    if shared - SHARED and 2 * len(shared) >= min(len(set(a)), len(set(b))):
        return True
    return difflib.SequenceMatcher(None, joined_a, joined_b).ratio() >= 0.9


def _streets(address: str) -> set[tuple[str, str]]:
    """{("4545", "university")}: the street number and the street's first word."""
    return {m.groups() for part in _plain(address).split(",") for m in STREET.finditer(part)}


def _units(address: str) -> set[str]:
    """{"103a"}: suite / unit numbers, however they are written (Ste 103A, #103A, Unit 103A)."""
    return {u for u in UNIT.findall(_plain(address)) if u}


def same_address(ours: str, google: str, metres: float | None) -> bool:
    """Same street number, or a pin close by (big buildings have several numbers), and no
    conflicting unit: two shops in one plaza share a street number but not a unit."""
    a, b = _units(ours), _units(google)
    if a and b and not a & b:
        return False
    return bool(_streets(ours) & _streets(google)) or (metres is not None and metres <= NEARBY_METRES)


def mismatch(name: str, address: str, data_addr: str, place: dict, metres: float | None) -> str | None:
    """Why `place` does not look like our restaurant, or None if it does.

    address is what the card shows; data_addr is the guide's Maps query: "English name,
    street address, city". Either one may carry the unit number.
    """
    maps_name, _, street = (data_addr or "").partition(",")
    google_name, google_address = place.get("name") or "", place.get("address") or ""
    if not any(same_name(n, google_name) for n in (maps_name, name) if n):
        return f"Google returned another name: “{google_name}” (asked for “{maps_name.strip() or name}”)"
    if not same_address(f"{street}, {address}", google_address, metres):
        return f"Google returned another address: “{google_address}” (the guide has “{address}”)"
    return None

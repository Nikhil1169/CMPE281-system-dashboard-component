"""Address lookup for the home data sheet (F1.5, Table 15: the geocoder is external).

GET /geo/search?q=   suggestions while the user types an address (street, city, state, ZIP and a point)
GET /geo/reverse     the address at a point, when the user moves the pin

Backed by Photon (OpenStreetMap, no key, made for search-as-you-type), limited to the South Bay. OSM often has the
street but not the house number: then the number the user typed is kept and `exact` is false, so the page asks
them to drag the pin to the door. If Photon is unreachable (GEOCODER_URL=off, no internet) the offline street list
of map_service answers instead, so the page never breaks.
"""
import asyncio
import os
import re
import time

import httpx
from fastapi import APIRouter, Depends, Query

from app.rules.access_policy import User
from app.routers.deps import current_user
from app.services.map_service import STREET_POINTS

router = APIRouter(tags=["homes and map"])

GEOCODER_URL = os.getenv("GEOCODER_URL", "https://photon.komoot.io")
BBOX = "-122.25,37.10,-121.55,37.55"          # San Jose and its neighbours
STATES = {"California": "CA", "Nevada": "NV", "Oregon": "OR", "Arizona": "AZ", "Washington": "WA", "Texas": "TX",
          "New York": "NY"}
ABBR = {"rd": "road", "st": "street", "ave": "avenue", "av": "avenue", "blvd": "boulevard", "dr": "drive", "ln": "lane",
        "ct": "court", "expy": "expressway", "pkwy": "parkway", "hwy": "highway", "pl": "place", "cir": "circle",
        "n": "north", "s": "south", "e": "east", "w": "west"}
_cache: dict[str, tuple[float, list]] = {}


def _state(name: str | None) -> str:
    if not name:
        return ""
    return STATES.get(name, name if len(name) == 2 else name[:2].upper())


def _item(p: dict, coords: list, number: str | None) -> dict | None:
    street = p.get("street") or (p.get("name") if p.get("type") == "street" else None)
    if not street:
        return None
    exact = bool(p.get("housenumber"))
    num = p.get("housenumber") or number
    line = f"{num} {street}" if num else street
    city, state, zip_ = p.get("city") or p.get("locality") or "", _state(p.get("state")), p.get("postcode") or ""
    return {"label": ", ".join(x for x in (line, city, f"{state} {zip_}".strip()) if x), "addressLine": line,
            "city": city, "state": state, "zip": zip_, "lat": round(coords[1], 6), "lng": round(coords[0], 6),
            "exact": exact}


async def _photon(path: str, params: dict) -> list | None:
    if GEOCODER_URL == "off":
        return None
    key = path + repr(sorted(params.items()))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    try:
        async with httpx.AsyncClient(timeout=4.0, headers={"User-Agent": "SafeNest-dashboard/1.0"}) as c:
            r = await c.get(f"{GEOCODER_URL}{path}", params={**params, "lang": "en"})
            r.raise_for_status()
            feats = r.json().get("features", [])
    except Exception:
        return None
    if len(_cache) > 500:
        _cache.clear()
    _cache[key] = (time.time(), feats)
    return feats


def _offline_search(rest: str, number: str | None) -> list:
    out = []
    for street, (lat, lng) in STREET_POINTS.items():
        name = " ".join(w.upper() if len(w) == 1 else w.capitalize() for w in street.split())
        if rest.lower() in street or street in rest.lower():
            line = f"{number} {name}" if number else name
            out.append({"label": f"{line}, San Jose, CA", "addressLine": line, "city": "San Jose", "state": "CA",
                        "zip": "", "lat": lat, "lng": lng, "exact": False})
    return out[:5]


@router.get("/geo/search")
async def search(q: str = Query(..., min_length=3, max_length=120), user: User = Depends(current_user)):
    q = q.strip()
    m = re.match(r"^(\d+[A-Za-z]?)\s+(.*)$", q)
    number, rest = (m.group(1), m.group(2)) if m else (None, q)
    items, seen = [], set()
    near = {"limit": 8, "bbox": BBOX, "lat": 37.3337, "lon": -121.8907}        # rank San Jose first
    if number:
        # Photon matches loosely ("500 Story" -> "500 Stanford ..."): keep house hits on the typed street, and add
        # the street itself (OSM often lacks the number) so the typed number is kept on it. Both asked at once.
        full, street_only = await asyncio.gather(_photon("/api/", {"q": q, **near}), _photon("/api/", {"q": rest, **near}))
        words = [ABBR.get(w.strip(".,"), w.strip(".,")) for w in rest.lower().split()]

        def on_street(f):
            street = (f["properties"].get("street") or f["properties"].get("name") or "").lower()
            return bool(words) and all(any(s.startswith(w) for s in street.split()) for w in words if not w.isdigit())
        feats = None if full is None and street_only is None else (
            [f for f in full or [] if f["properties"].get("housenumber") == number and on_street(f)]
            + [f for f in street_only or [] if not f["properties"].get("housenumber") and on_street(f)])
    else:
        feats = await _photon("/api/", {"q": q, **near})
    if not feats:   # unreachable, or nothing found: the offline street list may still know it
        return {"items": _offline_search(rest, number), "source": "offline" if feats is None else "osm"}
    for f in feats:
        it = _item(f["properties"], f["geometry"]["coordinates"], number)
        if it and it["label"] not in seen:
            seen.add(it["label"])
            items.append(it)
    return {"items": items[:5], "source": "osm"}


@router.get("/geo/reverse")
async def reverse(lat: float = Query(..., ge=-90, le=90), lng: float = Query(..., ge=-180, le=180),
                  user: User = Depends(current_user)):
    feats = await _photon("/reverse", {"lat": round(lat, 6), "lon": round(lng, 6), "limit": 1})
    if feats:
        it = _item(feats[0]["properties"], [lng, lat], None)
        if it:
            return {"item": it, "source": "osm"}
    if feats is None:   # offline: the nearest known street
        street, _ = min(STREET_POINTS.items(), key=lambda kv: (kv[1][0] - lat) ** 2 + (kv[1][1] - lng) ** 2)
        name = " ".join(w.upper() if len(w) == 1 else w.capitalize() for w in street.split())
        return {"item": {"label": f"{name}, San Jose, CA", "addressLine": name, "city": "San Jose", "state": "CA",
                         "zip": "", "lat": lat, "lng": lng, "exact": False}, "source": "offline"}
    return {"item": None, "source": "osm"}

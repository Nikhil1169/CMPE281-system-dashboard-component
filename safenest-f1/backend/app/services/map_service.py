"""MapService (Fig. 6, Table 17, Algorithm 2): markers, statusOf, create, close."""
import asyncio
import hashlib

from app.errors import ApiError
from app.gateways.base import NeighborDown
from app.gateways.neighbors import gateways
from app.infra.cache import cache
from app.infra.kv import get_redis
from app.rules.access_policy import AccessPolicy, User
from app.rules.status_rule import StatusRule, is_open

# Offline geocoder used by the data sheet. The paper's geocoder is external; if it fails (or the
# address is unknown here) the page asks the user to click the home on the map (Table 15).
STREET_POINTS = {
    "s 10th st": (37.3361, -121.8800), "n 1st st": (37.3460, -121.8930), "the alameda": (37.3320, -121.9050),
    "e santa clara st": (37.3390, -121.8850), "w san carlos st": (37.3230, -121.8990),
    "lincoln ave": (37.3090, -121.9010), "story rd": (37.3330, -121.8520), "almaden expy": (37.2700, -121.8770),
    "blossom hill rd": (37.2530, -121.8600), "tully rd": (37.3180, -121.8270), "berryessa rd": (37.3740, -121.8740),
    "meridian ave": (37.3010, -121.9150), "camden ave": (37.2650, -121.9200), "capitol expy": (37.3060, -121.8180),
    "stevens creek blvd": (37.3230, -121.9600), "willow st": (37.3100, -121.8950), "bascom ave": (37.3050, -121.9310),
}


def geocode(address_line: str, city: str) -> tuple[float, float] | None:
    a = address_line.lower()
    for street, (lat, lng) in STREET_POINTS.items():
        if street in a:
            digits = "".join(ch for ch in a if ch.isdigit())[:4] or "100"
            off = (int(digits) % 97) / 9700.0          # spread houses on the same street a little
            return round(lat + off * 0.6, 6), round(lng + off, 6)
    return None


def _box_key(user: User, bbox: str | None) -> str:
    scope = "all" if user.role == "staff" else ",".join(sorted(user.house_ids))
    return "cache:map:" + hashlib.sha1(f"{bbox}|{scope}".encode()).hexdigest()[:16]


class MapService:
    async def _status_data(self, ids: list[str]):
        gw = gateways()

        async def safe(coro):
            try:
                return await coro
            except (NeighborDown, ApiError):
                return None
        alerts, devices = await asyncio.gather(safe(gw.f3.open_alerts(ids)), safe(gw.f2.states(ids)))
        return alerts, devices

    async def markers(self, user: User, bbox: str | None, status_filter: list[str] | None,
                      q: str | None = None, page: int = 1, size: int = 500) -> dict:
        key = _box_key(user, bbox)
        items = await cache.get(key)
        if items is None:
            houses = await gateways().f4.houses(ids=AccessPolicy.scope_of(user), bbox=bbox)
            ids = [h["houseId"] for h in houses]
            alerts, devices = await self._status_data(ids) if ids else ({}, {})
            items = []
            r = get_redis()
            for h in houses:
                hid = h["houseId"]
                a = alerts.get(hid, []) if alerts is not None else None
                d = devices.get(hid, []) if devices is not None else None
                color = StatusRule.house_status(a, d)
                note = None
                if alerts is None:
                    note = "alert data unavailable"
                elif devices is None:
                    note = "device data unavailable"
                items.append({"houseId": hid, "name": h["name"], "address": h["address"], "lat": h["lat"],
                              "lng": h["lng"], "status": color,
                              "openAlerts": len([x for x in (a or []) if is_open(x)]),
                              "devicesOnline": len([x for x in (d or []) if x["state"] == "online"]),
                              "devicesTotal": len(d or []), "note": note})
                await r.set(f"color:{hid}", color)
            await cache.set(key, items, 10)
        counts = {c: 0 for c in ("red", "yellow", "green", "gray")}
        for it in items:
            counts[it["status"]] += 1
        sel = items
        if status_filter:
            sel = [i for i in sel if i["status"] in status_filter]
        if q:
            ql = q.lower()
            sel = [i for i in sel if ql in i["name"].lower() or ql in i["address"].lower() or ql in i["houseId"].lower()]
        size = min(size, 500)
        return {"items": sel[(page - 1) * size: page * size], "counts": counts, "page": page, "size": size,
                "total": len(sel)}

    async def status_of(self, house_id: str) -> tuple[str, str | None, list | None, list | None]:
        """Color of one house with a short reason. Returns (color, reason, alerts, devices)."""
        alerts, devices = await self._status_data([house_id])
        a = alerts.get(house_id, []) if alerts is not None else None
        d = devices.get(house_id, []) if devices is not None else None
        color = StatusRule.house_status(a, d)
        reason = None
        if a is None:
            reason = "alert data unavailable"
        elif d is None:
            reason = "device data unavailable"
        elif not d:
            reason = "no devices yet"
        elif color == "red":
            reason = "open emergency alert"
        elif color == "yellow":
            reason = "open warning" if any(x["severity"] in ("security", "safety") for x in a) else "device offline > 10 min"
        return color, reason, a, d

    async def create(self, user: User, body: dict) -> dict:
        if body.get("lat") is None or body.get("lng") is None:
            pt = geocode(body["addressLine"], body["city"])
            if not pt:
                raise ApiError(400, "We could not find this address. Click the home on the map.",
                               [{"field": "lat", "message": "Click the home on the map"}], code="GEOCODE_FAILED")
            body["lat"], body["lng"] = pt
        if user.role == "owner":
            body["ownerEmail"] = user.email
        house = await gateways().f4.create_house(body)
        if user.role != "staff" and house["houseId"] not in user.house_ids:
            # the creator owns the new home from now on; the next calls (rooms) carry it in their token
            user.house_ids.append(house["houseId"])
        # room setup (Table 16: Add a home -> room setup): start from a default layout the device team can move
        import uuid as _uuid
        base = [("Living room", "living", 0, 0, .5, .55), ("Kitchen", "kitchen", .5, 0, .5, .4), ("Hall", "hall", .5, .4, .5, .15),
                ("Bedroom", "bedroom", 0, .55, .55, .45), ("Bathroom", "bathroom", .55, .55, .45, .45)]
        await gateways().f4.save_rooms(house["houseId"], [
            {"roomId": f"R-{_uuid.uuid4().hex[:6].upper()}", "name": n, "type": t, "floor": 1, "x": x, "y": y, "w": w, "h": h,
             "audioOn": False, "cameraOn": False, "sensitivity": 3, "version": 1, "applyState": "applied",
             "schedule": [{"days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"], "from": "00:00", "to": "23:59"}]}
            for (n, t, x, y, w, h) in base])
        await cache.drop("cache:map:")
        await gateways().f4.audit(user.id, "house.create", house["houseId"])
        return house

    async def close(self, user: User, house_id: str, reason: str):
        """A house cannot be closed while it has an open emergency alert (4.6)."""
        open_alerts = (await gateways().f3.open_alerts([house_id])).get(house_id, [])
        if any(a["severity"] == "emergency" for a in open_alerts):
            raise ApiError(409, "This home has an open emergency alert. Resolve it before closing the home.")
        await gateways().f4.close_house(house_id, reason)
        await cache.drop("cache:map:")
        await gateways().f4.audit(user.id, "house.close", house_id, reason)


map_service = MapService()

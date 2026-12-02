"""Floor plan (H6, H7), room monitoring profile (H8, H9, Algorithm 5) and alert actions (Table 23).

Split out of MapService to keep files short; the rules are the paper's.
"""
import asyncio

from app.errors import ApiError
from app.gateways.base import NeighborDown
from app.gateways.neighbors import gateways
from app.infra.cache import cache
from app.rules.access_policy import AccessPolicy, User
from app.rules.alert_actions import ACTION_TO_STATUS, allowed_actions, f3_steps
from app.rules.room_rule import camera_locked, check_room_profile
from app.rules.status_rule import StatusRule, is_open


def rooms_overlap(rooms: list[dict]) -> tuple[str, str] | None:
    """Two rooms on the same floor overlap if their rectangles intersect (H7 answers 400)."""
    for i, a in enumerate(rooms):
        for b in rooms[i + 1:]:
            if a.get("floor", 1) != b.get("floor", 1):
                continue
            if a["x"] < b["x"] + b["w"] - 1e-9 and b["x"] < a["x"] + a["w"] - 1e-9 and \
               a["y"] < b["y"] + b["h"] - 1e-9 and b["y"] < a["y"] + a["h"] - 1e-9:
                return a["roomId"], b["roomId"]
    return None


async def _safe(coro):
    try:
        return await coro
    except (NeighborDown, ApiError):
        return None


class HouseService:
    async def floorplan(self, house_id: str, floor: int = 1) -> dict:
        gw = gateways()
        rooms_all, devices, alerts = await asyncio.gather(
            gw.f4.rooms(house_id), _safe(gw.f2.devices(house_id)), _safe(gw.f3.open_alerts([house_id])))
        alert_items = alerts.get(house_id, []) if alerts is not None else None
        floors = sorted({r["floor"] for r in rooms_all}) or [1]
        rooms = []
        for r in [r for r in rooms_all if r["floor"] == floor]:
            ra = [a for a in alert_items if a["roomId"] == r["roomId"]] if alert_items is not None else None
            rd = [d for d in devices if d["roomId"] == r["roomId"]] if devices is not None else None
            rooms.append({"roomId": r["roomId"], "name": r["name"], "type": r["type"], "floor": r["floor"],
                          "x": r["x"], "y": r["y"], "w": r["w"], "h": r["h"],
                          "status": StatusRule.room_status(ra, rd),
                          "openAlerts": len([a for a in (ra or []) if is_open(a)]),
                          "audioOn": r["audioOn"], "cameraOn": r["cameraOn"],
                          "cameraLocked": camera_locked(r["type"]), "applyState": r["applyState"]})
        room_ids = {r["roomId"] for r in rooms}
        devs = [{"deviceId": d["deviceId"], "type": d["type"], "name": d["name"], "roomId": d["roomId"],
                 "x": d["x"], "y": d["y"], "state": d["state"], "signalDbm": d["signalDbm"],
                 "lastSeen": d["lastSeen"]} for d in (devices or []) if d["roomId"] in room_ids]
        return {"houseId": house_id, "floor": floor, "floors": floors, "rooms": rooms, "devices": devs,
                "partial": devices is None or alert_items is None,
                "notice": None if devices is not None else "Device data unavailable: showing last known layout."}

    async def save_floorplan(self, user: User, house_id: str, body: dict) -> dict:
        current = {r["roomId"]: r for r in await gateways().f4.rooms(house_id)}
        rooms = body.get("rooms", [])
        for r in rooms:
            if r["roomId"] not in current:
                raise ApiError(400, f"Unknown room {r['roomId']}")
            if r["w"] <= 0 or r["h"] <= 0:
                raise ApiError(400, "Room size must be positive")
        merged = {**{k: {**v} for k, v in current.items()}, **{r["roomId"]: {**current[r["roomId"]], **r} for r in rooms}}
        clash = rooms_overlap(list(merged.values()))
        if clash:
            raise ApiError(400, f"Rooms overlap: {clash[0]} and {clash[1]}", {"rooms": list(clash)})
        await gateways().f4.save_rooms(house_id, rooms)
        for d in body.get("devices", []):
            await gateways().f2.update_device(d["deviceId"], {"x": d["x"], "y": d["y"],
                                                              **({"roomId": d["roomId"]} if "roomId" in d else {})})
        await gateways().f4.audit(user.id, "floorplan.save", house_id)
        return await self.floorplan(house_id, body.get("floor", 1))

    async def _room(self, house_id: str, room_id: str) -> dict:
        for r in await gateways().f4.rooms(house_id):
            if r["roomId"] == room_id:
                return r
        raise ApiError(404, "Room not found")

    async def get_profile(self, house_id: str, room_id: str) -> dict:
        r = await self._room(house_id, room_id)
        subs = await _safe(gateways().f4.subscriptions(house_id)) or []
        active = sorted({s["serviceType"] for s in subs if s["status"] == "active"})
        return {"roomId": room_id, "name": r["name"], "type": r["type"],
                "audio": {"enabled": r["audioOn"], "sensitivity": r["sensitivity"]},
                "camera": {"enabled": r["cameraOn"], "locked": camera_locked(r["type"])},
                "schedule": r["schedule"], "version": r["version"], "applyState": r["applyState"],
                "activeServices": active}

    async def save_profile(self, user: User, house_id: str, room_id: str, p: dict) -> dict:
        """Algorithm 5. 403 locked camera, 409 old version, 502 device manager down; 202 pending."""
        if not AccessPolicy.can(user, "room_monitor", house_id):
            raise ApiError(403, "You may not change this room.")
        room = await self._room(house_id, room_id)
        cam = bool(p.get("camera", {}).get("enabled"))
        aud = bool(p.get("audio", {}).get("enabled"))
        subs = await gateways().f4.subscriptions(house_id)
        active = {s["serviceType"] for s in subs if s["status"] == "active"}
        verdict = check_room_profile(room["type"], cam, aud, active)
        if verdict["message"] == "Locked":
            raise ApiError(403, verdict["reason"], {"field": "camera"}, code="LOCKED_CHOICE")
        if verdict["message"] == "Subscription":
            raise ApiError(400, verdict["reason"], [{"field": "camera" if cam and "video" not in active else "audio",
                                                     "message": "Subscribe first"}], code="SUBSCRIPTION_REQUIRED")
        if p.get("version") != room["version"]:
            raise ApiError(409, "This profile was changed by someone else. Reload and repeat the change.")
        sens = int(p.get("audio", {}).get("sensitivity", room["sensitivity"]))
        if not 1 <= sens <= 5:
            raise ApiError(400, "Sensitivity must be 1 to 5", [{"field": "audio.sensitivity", "message": "1 to 5"}])
        new_version = room["version"] + 1
        gw = gateways()
        devices = [d for d in await gw.f2.devices(house_id) if d["roomId"] == room_id]
        await gw.f4.save_rooms(house_id, [{"roomId": room_id, "audioOn": aud, "cameraOn": cam, "sensitivity": sens,
                                           "schedule": p.get("schedule", room["schedule"]), "version": new_version,
                                           "applyState": "pending" if devices else "applied"}])
        cfg = {"audio": {"enabled": aud, "sensitivity": sens}, "camera": {"enabled": cam},
               "schedule": p.get("schedule", room["schedule"]), "version": new_version}
        try:
            for d in devices:
                if d["state"] != "offline":
                    await gw.f2.apply_config(d["deviceId"], cfg)
        except NeighborDown:
            raise ApiError(502, "The device manager is not reachable. The profile was saved and will apply later.")
        await gw.f4.audit(user.id, "room.profile", f"{house_id}/{room_id}", f"v{new_version}")
        return {"version": new_version, "applyState": "pending" if devices else "applied"}

    async def alert_action(self, user: User, alert_id: str, action: str) -> dict:
        a = await gateways().f3.alert(alert_id)
        sees = AccessPolicy.can_read(user, a["houseId"])
        allowed = allowed_actions(user.role, sees, a["status"])
        if allowed["hide"]:
            raise ApiError(404, "Alert not found")
        if action not in ACTION_TO_STATUS:
            raise ApiError(400, "Unknown action", [{"field": "action", "message": "acknowledge, resolve or false_alarm"}])
        if not allowed[action]:
            raise ApiError(403, f"You may not {action.replace('_', ' ')} this alert now.",
                           {"allowed": [k for k, v in allowed.items() if v and k != "hide"]})
        res = a
        for step in f3_steps(action, a["status"]):     # Table 23 (who may) within Table 45 (which transition)
            try:
                res = await gateways().f3.patch_alert(alert_id, step, res["version"])
            except ApiError as e:
                if e.status == 409:
                    raise ApiError(409, "Someone else changed this alert just now. Reload it and try again.")
                raise
        await cache.drop(f"cache:own:{a['houseId']}")
        await gateways().f4.audit(user.id, f"alert.{action}", alert_id)
        res["allowed"] = allowed_actions(user.role, True, res["status"])
        return res


house_service = HouseService()

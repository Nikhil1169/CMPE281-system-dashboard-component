"""MapRouter (Fig. 6): H1-H9 of Table 8, plus the F2 device and F3 alert calls the pages make
(Table 26: "F2 device APIs", "F3 alert APIs"), passed through with the access checks of Table 13/23."""
from fastapi import APIRouter, Depends, Header, Query, Response
from pydantic import BaseModel, Field, field_validator

from app.errors import ApiError
from app.gateways.neighbors import gateways
from app.infra.cache import cache
from app.infra.limits import idem_get, idem_put
from app.rules.access_policy import AccessPolicy, User
from app.rules.alert_actions import allowed_actions
from app.routers.deps import current_user, house_guard, require
from app.services.house_service import house_service
from app.services.map_service import map_service

router = APIRouter(tags=["map and houses"])
STATUSES = {"red", "yellow", "green", "gray"}


# ---------------- H1 ----------------
@router.get("/map/houses")
async def map_houses(bbox: str | None = None, status: str | None = None, q: str | None = None,
                     page: int = Query(1, ge=1), size: int = Query(500, ge=1, le=500),
                     user: User = Depends(current_user)):
    if bbox:
        try:
            mnx, mny, mxx, mxy = [float(v) for v in bbox.split(",")]
            assert mnx < mxx and mny < mxy and -180 <= mnx <= 180 and -90 <= mny <= 90
        except Exception:
            raise ApiError(400, "Bad bbox. Use minLng,minLat,maxLng,maxLat.", [{"field": "bbox", "message": "minLng,minLat,maxLng,maxLat"}])
    st = [s for s in (status or "").split(",") if s]
    if any(s not in STATUSES for s in st):
        raise ApiError(400, "Bad status filter", [{"field": "status", "message": "red, yellow, green, gray"}])
    return await map_service.markers(user, bbox, st or None, q, page, size)


# ---------------- H2-H5 ----------------
class Contact(BaseModel):
    name: str = Field(min_length=1)
    type: str = Field(pattern="^(emergency|family|caregiver|doctor|neighbor)$")
    phone: str = ""
    email: str = ""
    priority: int = 1


class HouseIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    addressLine: str = Field(min_length=3)
    city: str = Field(min_length=2)
    state: str = Field(min_length=2, max_length=2)
    zip: str = Field(pattern=r"^\d{5}(-\d{4})?$")
    timezone: str = "America/Los_Angeles"
    residents: list[dict] = []
    ownerEmail: str | None = None
    contacts: list[Contact] = []
    lat: float | None = None
    lng: float | None = None

    @field_validator("contacts")
    @classmethod
    def one_emergency(cls, v):
        if not any(c.type == "emergency" for c in v):
            raise ValueError("At least one emergency contact is needed")
        return v


class HouseUpdate(BaseModel):
    version: int
    name: str | None = None
    addressLine: str | None = None
    city: str | None = None
    state: str | None = None
    zip: str | None = Field(None, pattern=r"^\d{5}(-\d{4})?$")
    timezone: str | None = None
    residents: list[dict] | None = None
    lat: float | None = None
    lng: float | None = None


async def _house_record(house_id: str) -> dict:
    gw = gateways()
    h = await gw.f4.house(house_id)
    color, reason, _, _ = await map_service.status_of(house_id)
    subs = await gw.f4.subscriptions(house_id)
    h["status"] = "closed" if h["lifecycle"] == "closed" else color
    h["statusReason"] = reason
    h["subscription"] = {"active": [s["serviceType"] for s in subs if s["status"] == "active"], "count": len(subs)}
    h["contacts"] = await gw.f4.contacts(house_id)
    return h


@router.get("/houses/{house_id}")
async def get_house(house_id: str, user: User = Depends(current_user)):
    await house_guard(user, "house_read", house_id)
    return await _house_record(house_id)


@router.post("/houses", status_code=201)
async def create_house(body: HouseIn, idempotency_key: str | None = Header(None),
                       user: User = Depends(require("house_create"))):
    earlier = await idem_get(user.id, idempotency_key)
    if earlier:
        return earlier
    data = body.model_dump()
    data["contacts"] = [c.model_dump() for c in body.contacts]
    house = await map_service.create(user, data)
    out = {"houseId": house["houseId"], "record": house}
    await idem_put(user.id, idempotency_key, out)
    return out


@router.put("/houses/{house_id}")
async def update_house(house_id: str, body: HouseUpdate, user: User = Depends(current_user)):
    await house_guard(user, "house_update", house_id)
    data = {k: v for k, v in body.model_dump().items() if v is not None}
    rec = await gateways().f4.update_house(house_id, data)
    await cache.drop("cache:map:")
    await cache.drop(f"cache:own:{house_id}")
    await gateways().f4.audit(user.id, "house.update", house_id)
    return rec


@router.delete("/houses/{house_id}", status_code=204)
async def close_house(house_id: str, reason: str = Query(..., min_length=3),
                      user: User = Depends(require("house_close"))):
    await house_guard(user, "house_close", house_id)
    await map_service.close(user, house_id, reason)
    return Response(status_code=204)


@router.put("/houses/{house_id}/contacts")
async def put_contacts(house_id: str, body: dict, user: User = Depends(current_user)):
    """D12."""
    await house_guard(user, "settings", house_id)
    contacts = [Contact(**c) for c in body.get("contacts", [])]
    if not any(c.type == "emergency" for c in contacts):
        raise ApiError(400, "At least one contact must be of type emergency.", [{"field": "contacts", "message": "Add an emergency contact"}])
    saved = await gateways().f4.put_contacts(house_id, [c.model_dump() for c in contacts])
    await gateways().f4.audit(user.id, "contacts.save", house_id)
    return {"items": saved}


@router.get("/houses/{house_id}/contacts")
async def get_contacts(house_id: str, user: User = Depends(current_user)):
    """D11."""
    await house_guard(user, "settings", house_id)
    return {"items": await gateways().f4.contacts(house_id)}


# ---------------- H6-H7 ----------------
class RoomPos(BaseModel):
    roomId: str
    floor: int = 1
    x: float
    y: float
    w: float
    h: float


class DevicePos(BaseModel):
    deviceId: str
    x: float
    y: float
    roomId: str | None = None


class FloorplanIn(BaseModel):
    floor: int = 1
    rooms: list[RoomPos] = []
    devices: list[DevicePos] = []


@router.get("/houses/{house_id}/floorplan")
async def floorplan(house_id: str, floor: int = 1, user: User = Depends(current_user)):
    await house_guard(user, "floor_read", house_id)
    return await house_service.floorplan(house_id, floor)


@router.put("/houses/{house_id}/floorplan")
async def save_floorplan(house_id: str, body: FloorplanIn, user: User = Depends(current_user)):
    await house_guard(user, "floor_write", house_id)
    return await house_service.save_floorplan(user, house_id, body.model_dump(exclude_none=True))


# ---------------- H8-H9 ----------------
class Audio(BaseModel):
    enabled: bool
    sensitivity: int = Field(3, ge=1, le=5)


class Camera(BaseModel):
    enabled: bool


class ProfileIn(BaseModel):
    audio: Audio
    camera: Camera
    schedule: list[dict] = []
    version: int


@router.get("/houses/{house_id}/rooms/{room_id}/monitoring")
async def get_monitoring(house_id: str, room_id: str, user: User = Depends(current_user)):
    await house_guard(user, "room_monitor", house_id)
    return await house_service.get_profile(house_id, room_id)


@router.put("/houses/{house_id}/rooms/{room_id}/monitoring", status_code=202)
async def put_monitoring(house_id: str, room_id: str, body: ProfileIn, user: User = Depends(current_user)):
    await house_guard(user, "room_monitor", house_id)
    return await house_service.save_profile(user, house_id, room_id, body.model_dump())


# ---------------- F2 device APIs through the dashboard (F1.11) ----------------
class DeviceIn(BaseModel):
    type: str = Field(min_length=2)
    roomId: str
    name: str | None = None
    x: float = 0.5
    y: float = 0.5
    firmware: str | None = None


class DeviceUpdate(BaseModel):
    name: str | None = None
    type: str | None = None
    roomId: str | None = None
    x: float | None = None
    y: float | None = None
    firmware: str | None = None


@router.get("/houses/{house_id}/devices")
async def list_devices(house_id: str, user: User = Depends(current_user)):
    await house_guard(user, "devices_read", house_id)
    try:
        items = await gateways().f2.devices(house_id)
        return {"items": items, "partial": False}
    except Exception:
        raise ApiError(502, "The device manager is not reachable. Showing nothing new.")


@router.post("/houses/{house_id}/devices", status_code=201)
async def add_device(house_id: str, body: DeviceIn, user: User = Depends(current_user)):
    await house_guard(user, "devices", house_id)
    rooms = {r["roomId"] for r in await gateways().f4.rooms(house_id)}
    if body.roomId not in rooms:
        raise ApiError(400, "Unknown room", [{"field": "roomId", "message": "Choose a room of this home"}])
    d = await gateways().f2.add_device(house_id, body.model_dump(exclude_none=True))
    await gateways().f4.audit(user.id, "device.add", d["deviceId"], house_id)
    return d


async def _device_house(device_id: str) -> str:
    return (await gateways().f2.device_state(device_id))["houseId"]


@router.put("/devices/{device_id}")
async def update_device(device_id: str, body: DeviceUpdate, user: User = Depends(current_user)):
    await house_guard(user, "devices", await _device_house(device_id))
    d = await gateways().f2.update_device(device_id, body.model_dump(exclude_none=True))
    await gateways().f4.audit(user.id, "device.update", device_id)
    return d


@router.delete("/devices/{device_id}", status_code=204)
async def delete_device(device_id: str, reason: str = Query(..., min_length=3), user: User = Depends(current_user)):
    await house_guard(user, "devices", await _device_house(device_id))
    await gateways().f2.delete_device(device_id, reason)
    await gateways().f4.audit(user.id, "device.delete", device_id, reason)
    return Response(status_code=204)


@router.post("/devices/{device_id}/wifi-test")
async def wifi_test(device_id: str, user: User = Depends(current_user)):
    await house_guard(user, "devices", await _device_house(device_id))
    return await gateways().f2.wifi_test(device_id)


# ---------------- F3 alert APIs through the dashboard (F1.10, Table 23) ----------------
@router.get("/alerts")
async def list_alerts(houseId: str | None = None, status: str | None = None, severity: str | None = None,
                      type: str | None = None, roomId: str | None = None, frm: str | None = Query(None, alias="from"),
                      to: str | None = None, page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=200),
                      user: User = Depends(current_user)):
    if houseId:
        await house_guard(user, "house_read", houseId)
        q_houses = None
    else:
        q_houses = AccessPolicy.scope_of(user)
    q = {"houseId": houseId, "status": status, "severity": severity, "type": type, "roomId": roomId,
         "from": frm, "to": to, "page": page, "size": size}
    if q_houses is not None:
        q["houseIds"] = ",".join(q_houses)
    res = await gateways().f3.alerts(q)
    rooms_cache: dict[str, dict] = {}
    for a in res["items"]:
        if a["houseId"] not in rooms_cache:
            try:
                rooms_cache[a["houseId"]] = {r["roomId"]: r["name"] for r in await gateways().f4.rooms(a["houseId"])}
            except Exception:
                rooms_cache[a["houseId"]] = {}
        a["room"] = rooms_cache[a["houseId"]].get(a["roomId"], a["roomId"])
        a["allowed"] = allowed_actions(user.role, True, a["status"])
    return res


@router.get("/alerts/{alert_id}")
async def get_alert(alert_id: str, user: User = Depends(current_user)):
    a = await gateways().f3.alert(alert_id)
    if not AccessPolicy.can_read(user, a["houseId"]):
        raise ApiError(404, "Alert not found")            # Table 23 R6: hide the alert
    rooms = {r["roomId"]: r["name"] for r in await gateways().f4.rooms(a["houseId"])}
    a["room"] = rooms.get(a["roomId"], a["roomId"])
    a["allowed"] = allowed_actions(user.role, True, a["status"])
    a["snapshotUrl"] = f"/api/v1/media{a['snapshotUrl'][len('/media'):]}" if a.get("snapshotUrl") else None
    house = await gateways().f4.house(a["houseId"])
    a["houseName"], a["address"] = house["name"], house["address"]
    return a


@router.get("/alerts/{alert_id}/clip")
async def alert_clip(alert_id: str, token: str = Query(..., max_length=512)):
    """The alert's audio clip, streamed from F3. No session needed: F3 checks its signed token (5 minutes),
    and the browser still talks only to the dashboard."""
    r = await gateways().f3.clip(alert_id, token)
    if r.status_code != 200:
        raise ApiError(404 if r.status_code == 404 else 403, "The clip link has expired. Reload the alert.")
    return Response(content=r.content, media_type=r.headers.get("content-type", "audio/wav"),
                    headers={"Cache-Control": "private, max-age=300"})


class AlertAction(BaseModel):
    action: str = Field(pattern="^(acknowledge|resolve|false_alarm)$")


@router.patch("/alerts/{alert_id}")
async def act_on_alert(alert_id: str, body: AlertAction, user: User = Depends(current_user)):
    return await house_service.alert_action(user, alert_id, body.action)

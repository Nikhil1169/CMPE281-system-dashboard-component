"""STUB of F2 Home IoT Device Manager (teammate's component).

Endpoints from paper Table 12 (F2 rows). device.state events go on evt:house:{id} (Table 11).
Extra, clearly marked:
  GET  /devices/state?houseIds=  batch read used by Algorithm 2 (F2.states(ids))
  POST /sim/devices/{id}/state   simulator only, to change a device state for the live demo
"""
import asyncio
import random
import uuid

from fastapi import FastAPI, HTTPException, Request
from sqlalchemy import delete, insert, select, update

from stubs import db
from stubs.common import device_api, not_found, now_iso, publish

app = FastAPI(title="F2 device manager (stub)")
CONFIG_APPLY_DELAY = 1.5  # seconds the "device" takes to acknowledge a new configuration


def _get(c, device_id):
    r = c.execute(select(db.devices).where(db.devices.c.device_id == device_id)).first()
    if not r:
        not_found("device")
    return r


async def _emit_state(r, **extra):
    data = {"deviceId": r.device_id, "houseId": r.house_id, "roomId": r.room_id, "state": r.state,
            "signalDbm": r.signal_dbm, "lastSeen": r.last_seen, "offlineSince": r.offline_since}
    data.update(extra)
    await publish(f"evt:house:{r.house_id}", "device.state", data)


@app.get("/houses/{house_id}/devices")
def house_devices(house_id: str):
    with db.engine.begin() as c:
        rows = c.execute(select(db.devices).where(db.devices.c.house_id == house_id)
                         .order_by(db.devices.c.device_id)).all()
    return {"items": [device_api(r) for r in rows]}


@app.get("/devices/state")
def batch_state(houseIds: str):
    ids = [i for i in houseIds.split(",") if i]
    with db.engine.begin() as c:
        rows = c.execute(select(db.devices).where(db.devices.c.house_id.in_(ids))).all()
    out: dict[str, list] = {i: [] for i in ids}
    for r in rows:
        out[r.house_id].append(device_api(r))
    return {"byHouse": out}


@app.get("/devices/{device_id}/state")
def device_state(device_id: str):
    with db.engine.begin() as c:
        return device_api(_get(c, device_id))


@app.post("/houses/{house_id}/devices", status_code=201)
async def add_device(house_id: str, request: Request):
    b = await request.json()
    if not b.get("type") or not b.get("roomId"):
        raise HTTPException(400, "type and roomId are required")
    did = "D-" + str(random.randint(3000, 9999))
    with db.engine.begin() as c:
        while c.execute(select(db.devices).where(db.devices.c.device_id == did)).first():
            did = "D-" + str(random.randint(3000, 9999))
        c.execute(insert(db.devices).values(
            device_id=did, house_id=house_id, room_id=b["roomId"], type=b["type"],
            name=b.get("name") or b["type"].replace("_", " ").title(), state="online",
            signal_dbm=b.get("signalDbm", -55), last_seen=now_iso(), offline_since=None,
            pos_x=b.get("x", 0.5), pos_y=b.get("y", 0.5), firmware=b.get("firmware", "1.4.2"),
            config={}, applied_version=0, apply_state="applied"))
        r = _get(c, did)
    await _emit_state(r)
    return device_api(r)


@app.put("/devices/{device_id}")
async def update_device(device_id: str, request: Request):
    b = await request.json()
    cols = {"name": "name", "type": "type", "roomId": "room_id", "x": "pos_x", "y": "pos_y",
            "firmware": "firmware"}
    with db.engine.begin() as c:
        _get(c, device_id)
        vals = {col: b[k] for k, col in cols.items() if k in b}
        if vals:
            c.execute(update(db.devices).where(db.devices.c.device_id == device_id).values(**vals))
        r = _get(c, device_id)
    return device_api(r)


@app.delete("/devices/{device_id}", status_code=204)
async def delete_device(device_id: str):
    with db.engine.begin() as c:
        r = _get(c, device_id)
        c.execute(delete(db.devices).where(db.devices.c.device_id == device_id))
    await publish(f"evt:house:{r.house_id}", "device.state",
                  {"deviceId": device_id, "houseId": r.house_id, "roomId": r.room_id, "state": "removed"})


async def _ack_config(device_id: str, version: int):
    await asyncio.sleep(CONFIG_APPLY_DELAY)
    with db.engine.begin() as c:
        r = c.execute(select(db.devices).where(db.devices.c.device_id == device_id)).first()
        if not r:
            return
        c.execute(update(db.devices).where(db.devices.c.device_id == device_id)
                  .values(applied_version=version, apply_state="applied", last_seen=now_iso()))
        r = _get(c, device_id)
    await _emit_state(r, appliedVersion=version, applyState="applied")


_tasks: set = set()


@app.put("/devices/{device_id}/config", status_code=202)
async def apply_config(device_id: str, request: Request):
    """Apply a room monitoring profile. The device acknowledges later with a device.state event."""
    b = await request.json()
    with db.engine.begin() as c:
        r = _get(c, device_id)
        if r.state == "offline":
            raise HTTPException(409, "Device is offline")
        c.execute(update(db.devices).where(db.devices.c.device_id == device_id)
                  .values(config=b, apply_state="pending"))
    t = asyncio.create_task(_ack_config(device_id, int(b.get("version", 0))))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)
    return {"deviceId": device_id, "applyState": "pending", "version": b.get("version")}


@app.post("/devices/{device_id}/wifi-test")
def wifi_test(device_id: str):
    with db.engine.begin() as c:
        r = _get(c, device_id)
    ok = r.state != "offline"
    return {"deviceId": device_id, "ok": ok, "signalDbm": r.signal_dbm if ok else None,
            "latencyMs": random.randint(18, 60) if ok else None, "testId": uuid.uuid4().hex[:8]}


@app.post("/sim/devices/{device_id}/state")
async def sim_state(device_id: str, request: Request):
    """Simulator only: set online / offline / degraded. offlineSince may be back-dated to test the 10-minute rule."""
    b = await request.json()
    state = b["state"]
    with db.engine.begin() as c:
        r = _get(c, device_id)
        vals = {"state": state, "last_seen": now_iso() if state != "offline" else r.last_seen}
        vals["offline_since"] = (b.get("offlineSince") or now_iso()) if state == "offline" else None
        if state == "degraded":
            vals["signal_dbm"] = -85
        elif state == "online":
            vals["signal_dbm"] = random.randint(-65, -45)
        c.execute(update(db.devices).where(db.devices.c.device_id == device_id).values(**vals))
        r = _get(c, device_id)
    await _emit_state(r)
    return device_api(r)

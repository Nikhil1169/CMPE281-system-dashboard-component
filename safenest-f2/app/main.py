"""F2 Home IoT Device Manager: REST API of paper Table 28 (V1-V15) under /api/v1, plus

- GET  /api/v1/devices/state?houseIds=   batch read for the dashboard's map (Algorithm 2: F2.states(ids));
- POST /api/v1/sim/devices/{id}/state    simulator only (demo): stop / resume a device's heartbeats.

Callers send a short-lived JWT (aud f2). The dashboard forwards the user (owner, device_team, staff) or calls as the
service; roles follow Table 28 (dt = device team, st = staff, ow = owner, sv = the dashboard's service). The house
scope is checked again here, whatever the dashboard checked.
"""
import asyncio
import contextlib
import logging
from datetime import datetime, timezone

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response

from app.broker import Bus
from app.config import settings
from app.core import STATUS, DeviceManager, Refused, parse
from app.neighbors import F3, F4, Events, NeighborDown, NeighborError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("f2")

bus = Bus()
dm = DeviceManager(F4(), F3(), Events(), bus)
_tasks: list[asyncio.Task] = []


async def _loops():
    """Load the records (retry until F4 answers), then sweep the offline rule and flush state to F4."""
    while True:
        try:
            await dm.load()
            break
        except Exception as e:
            log.warning("waiting for the data service: %s", e)
            await asyncio.sleep(3)
    asyncio.create_task(_provision())               # never blocks the offline sweep and the flush below
    last_flush = 0.0
    while True:
        await asyncio.sleep(2)
        try:
            await dm.sweep()
            now = asyncio.get_running_loop().time()
            if now - last_flush >= settings.flush_sec:
                last_flush = now
                await dm.flush()
        except Exception:
            log.exception("sweep failed")


async def _on_connect():
    """After a reconnect the broker may have lost its state (new volume): provision again, in the background."""
    if dm.loaded:
        dm.listening_since = 0.0                     # deaf until the logins are checked again
        dm.provisioned_houses.clear()
        asyncio.create_task(_provision())


async def _provision():
    """Gateway logins on the broker; retried until every house has one (the broker may be slow or restarting)."""
    while True:
        await bus.connected.wait()
        try:
            n = await dm.provision_gateways()
            dm.listening_since = dm.clock()          # the offline rule starts counting from here
            log.info("gateway logins ready (%d new, %d houses)", n, len(dm.provisioned_houses))
            return
        except Exception as e:
            log.warning("gateway provisioning will retry: %s", e)
            await asyncio.sleep(5)


@contextlib.asynccontextmanager
async def lifespan(app):
    bus.handler = dm.on_message
    bus.on_connect = _on_connect
    _tasks.extend([asyncio.create_task(bus.run()), asyncio.create_task(_loops())])
    yield
    for t in _tasks:
        t.cancel()
    await dm.flush()


app = FastAPI(title="SafeNest Device Manager (F2)", version="1.0.0", lifespan=lifespan,
              description="Home IoT devices: records, MQTT credentials, heartbeats, configuration, commands.")


@app.exception_handler(Refused)
async def _refused(_, e: Refused):
    return JSONResponse({"detail": e.message}, status_code=e.status)


@app.exception_handler(NeighborError)
async def _neighbor_error(_, e: NeighborError):
    return JSONResponse({"detail": e.detail}, status_code=e.status)


@app.exception_handler(NeighborDown)
async def _neighbor_down(_, e: NeighborDown):
    return JSONResponse({"detail": str(e)}, status_code=502)


# ---------- who is calling ----------

class Caller:
    def __init__(self, c: dict):
        self.sub, self.role = str(c.get("sub")), c.get("role", "")
        self.houses = set(c.get("houses") or [])
        self.name = c.get("name") or self.sub

    @property
    def code(self) -> str:   # Table 28 role codes
        return {"device_team": "dt", "staff": "st", "owner": "ow", "service": "sv"}.get(self.role, "?")

    def sees(self, house_id: str) -> bool:
        return self.role in ("staff", "service") or house_id in self.houses


def caller(authorization: str = Header("")) -> Caller:
    try:
        claims = jwt.decode(authorization.removeprefix("Bearer ").strip(), settings.jwt_secret,
                            algorithms=["HS256"], audience="f2")
    except jwt.PyJWTError:
        raise HTTPException(401, "invalid or missing token")
    return Caller(claims)


def need(c: Caller, roles: str, house_id: str | None = None):
    if c.code not in roles.split(","):
        raise HTTPException(403, "your role may not do this")
    if house_id and not c.sees(house_id):
        raise HTTPException(403, "not your home")


def scoped(c: Caller, device_id: str, roles: str) -> dict:
    d = dm.get(device_id)
    need(c, roles, d["houseId"])
    return d


PUBLIC = ("deviceId", "houseId", "roomId", "type", "model", "serial", "name", "state", "signalDbm", "battery",
          "lastSeen", "offlineSince", "x", "y", "firmware", "targetFirmware", "config", "configVersion",
          "appliedVersion", "applyState")


def out(d: dict) -> dict:
    return {k: d.get(k) for k in PUBLIC}


# ---------- V15 health ----------

@app.get("/health")
@app.get("/api/v1/health")
async def health():
    deps = {"broker": "up" if bus.connected.is_set() else "down", "f4": "up" if dm.loaded else "loading"}
    try:
        deps["redis"] = "up" if await dm.events.ping() else "down"
    except Exception:
        deps["redis"] = "down"
    ok = deps["broker"] == "up" and deps["redis"] == "up" and deps["f4"] == "up"
    body = {"status": "ok" if ok else "degraded", "deps": deps, "devices": len(dm.devices),
            "gateways": len(dm.gateways)}
    return JSONResponse(body, status_code=200 if ok else 503)


# ---------- V1-V5 devices ----------

@app.post("/api/v1/houses/{house_id}/devices", status_code=201)
async def register(house_id: str, request: Request, c: Caller = Depends(caller)):
    need(c, "dt,st,sv", house_id)
    d = await dm.register(house_id, await request.json(), c.name)
    return {**out(d), "mqtt": d["mqtt"]}


@app.get("/api/v1/houses/{house_id}/devices")
async def list_devices(house_id: str, status: str | None = None, roomId: str | None = None, type: str | None = None,
                       c: Caller = Depends(caller)):
    need(c, "dt,st,ow,sv", house_id)
    items = [d for d in dm.house(house_id) if (not status or d["state"] == status)
             and (not roomId or d["roomId"] == roomId) and (not type or d["type"] == type)]
    return {"items": [out(d) for d in items], "total": len(items)}


@app.get("/api/v1/devices/state")
async def batch_state(houseIds: str = "", c: Caller = Depends(caller)):
    if houseIds == "*" and c.role in ("staff", "service"):     # every house (the simulator's start-up read)
        ids = sorted({d["houseId"] for d in dm.devices.values()})
    else:
        ids = [h for h in houseIds.split(",") if h and c.sees(h)]
    return {"byHouse": {h: [out(d) for d in dm.house(h)] for h in ids}}


@app.get("/api/v1/devices/{device_id}")
async def get_device(device_id: str, c: Caller = Depends(caller)):
    return out(scoped(c, device_id, "dt,st,ow,sv"))


@app.put("/api/v1/devices/{device_id}")
async def update_device(device_id: str, request: Request, c: Caller = Depends(caller)):
    scoped(c, device_id, "dt,st,sv")
    return out(await dm.update(device_id, await request.json(), c.name))


@app.delete("/api/v1/devices/{device_id}", status_code=204)
async def delete_device(device_id: str, reason: str | None = Query(None), c: Caller = Depends(caller)):
    scoped(c, device_id, "dt,st,sv")
    await dm.close(device_id, reason, c.name)
    return Response(status_code=204)


# ---------- V6-V8 configuration ----------

@app.get("/api/v1/devices/{device_id}/config")
async def get_config(device_id: str, history: bool = False, c: Caller = Depends(caller)):
    d = scoped(c, device_id, "dt,st,sv")
    if history:
        return {"items": await dm.f4.configs(device_id)}
    return {"deviceId": device_id, "config": d.get("config") or {}, "configVersion": d.get("configVersion"),
            "appliedVersion": d.get("appliedVersion"), "applyState": d.get("applyState")}


@app.put("/api/v1/devices/{device_id}/config", status_code=202)
async def put_config(device_id: str, request: Request, c: Caller = Depends(caller)):
    # sv: the dashboard's scoped service; it forwards an owner only after its own checks (paper 2.1 note)
    scoped(c, device_id, "dt,st,sv,ow")
    return await dm.set_config(device_id, await request.json(), c.name)


@app.post("/api/v1/devices/{device_id}/config/rollback", status_code=202)
async def rollback(device_id: str, request: Request, c: Caller = Depends(caller)):
    scoped(c, device_id, "dt,st")
    body = await request.json()
    if not isinstance(body.get("toVersion"), int):
        raise HTTPException(400, "toVersion is required")
    return await dm.rollback(device_id, body["toVersion"], c.name)


# ---------- V9-V11 commands, Wi-Fi test ----------

@app.post("/api/v1/devices/{device_id}/commands", status_code=202)
async def command(device_id: str, request: Request, c: Caller = Depends(caller)):
    scoped(c, device_id, "dt,st")
    b = await request.json()
    return await dm.command(device_id, b.get("cmd"), b.get("args"), c.name)


@app.get("/api/v1/commands/{command_id}")
async def get_command(command_id: str, c: Caller = Depends(caller)):
    r = await dm.f4.command(command_id)
    need(c, "dt,st", r["houseId"])
    return {**r, "status": STATUS.get(r.get("status"), r.get("status")),
            "attempts": dm.commands.get(command_id, {}).get("attempts", 1)}


@app.post("/api/v1/devices/{device_id}/wifi-test")
async def wifi_test(device_id: str, request: Request, c: Caller = Depends(caller)):
    scoped(c, device_id, "dt,st,sv")
    body = await request.json() if (await request.body()) else {}
    return await dm.wifi_test(device_id, body)


# ---------- V12 state, V13 credentials, V14 gateway ----------

@app.get("/api/v1/devices/{device_id}/state")
async def device_state(device_id: str, from_: str | None = Query(None, alias="from"), to: str | None = None,
                       c: Caller = Depends(caller)):
    """Without from/to: the current record and state (what the dashboard reads). With them: the series (V12)."""
    d = scoped(c, device_id, "dt,st,ow,sv")
    if not from_:
        return out(d)
    start = parse(from_)
    if start is None:
        raise HTTPException(400, "from must be an ISO time")
    end = parse(to) if to else datetime.now(timezone.utc).timestamp()
    hours = max(1, min(336, int((datetime.now(timezone.utc).timestamp() - start) // 3600) + 1))
    rows = await dm.f4.telemetry_of(device_id, hours)
    series = [{"ts": r["ts"], "state": "degraded" if (r.get("signalDbm") or 0) < -80 else "online",
               "signalDbm": r.get("signalDbm"), "battery": r.get("battery")}
              for r in rows if start <= (parse(r["ts"]) or 0) <= end]
    return {"deviceId": device_id, "series": series}


@app.post("/api/v1/devices/{device_id}/credentials/rotate")
async def rotate(device_id: str, c: Caller = Depends(caller)):
    scoped(c, device_id, "dt,st")
    return await dm.rotate(device_id, c.name)


@app.get("/api/v1/houses/{house_id}/gateway")
async def gateway(house_id: str, c: Caller = Depends(caller)):
    need(c, "dt,st,sv", house_id)
    return dm.gateway(house_id)


# ---------- simulator only ----------

@app.post("/api/v1/sim/devices/{device_id}/state")
async def sim_state(device_id: str, request: Request, c: Caller = Depends(caller)):
    scoped(c, device_id, "st,sv")
    b = await request.json()
    return out(await dm.sim_state(device_id, b.get("state"), b.get("offlineSince")))

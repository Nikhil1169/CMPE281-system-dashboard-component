"""Records of the device manager (F2), paper Table 30: device records, configuration versions, the command log
and telemetry. F2 owns the device logic (MQTT, heartbeats, offline rule); this service only stores, under the same
tenant rule as every other table (Table 53). camelCase JSON, like the other endpoints added for the platform.

Telemetry (heartbeats every 30 s) goes to MongoDB `device_telemetry` with a 14-day TTL (paper section III, 3.8).
"""
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from ..db import mdb, pg_pool
from ..tenant import Ctx, context, set_tenant
from ._common import guard, iso

router = APIRouter()

# API field -> column, for the fields F2 may write
COLS = {"houseId": "house_id", "roomId": "room_id", "type": "type", "model": "model", "serial": "serial",
        "name": "name", "state": "status", "signalDbm": "signal_dbm", "battery": "battery",
        "lastSeen": "last_seen", "offlineSince": "offline_since", "x": "pos_x", "y": "pos_y", "firmware": "firmware",
        "targetFirmware": "target_firmware", "config": "config", "configVersion": "config_version",
        "appliedVersion": "applied_version", "applyState": "apply_state", "mqttUsername": "mqtt_username",
        "keyHash": "key_hash", "closedReason": "closed_reason"}
TIMES = {"lastSeen", "offlineSince"}


def _ts(v):
    if v is None or isinstance(v, datetime):
        return v
    t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _val(k, v):
    if k in TIMES:
        return _ts(v)
    if k == "config":
        return json.dumps(v or {})
    return v


def _z(v):
    """ISO time in UTC with Z, the shape the dashboard uses."""
    if v is None:
        return None
    return v.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _r(v):
    return None if v is None else round(v, 4)


def _device(r) -> dict:
    cfg = r["config"]
    return {"deviceId": r["device_id"], "houseId": r["house_id"], "roomId": r["room_id"], "type": r["type"],
            "model": r["model"], "serial": r["serial"], "name": r["name"], "state": r["status"],
            "signalDbm": r["signal_dbm"], "battery": r["battery"], "lastSeen": _z(r["last_seen"]),
            "offlineSince": _z(r["offline_since"]), "x": _r(r["pos_x"]), "y": _r(r["pos_y"]), "firmware": r["firmware"],
            "targetFirmware": r["target_firmware"], "config": json.loads(cfg) if isinstance(cfg, str) else (cfg or {}),
            "configVersion": r["config_version"], "appliedVersion": r["applied_version"],
            "applyState": r["apply_state"], "mqttUsername": r["mqtt_username"], "keyHash": r["key_hash"],
            "closedReason": r["closed_reason"], "createdAt": _z(r["created_at"])}


async def _audit(c, ctx: Ctx, action: str, house_id: str, details: dict):
    await c.execute("INSERT INTO audit_logs(user_id,action,entity,house_id,details) VALUES($1,$2,'device',$3,$4)",
                    int(ctx.user_id), action, house_id, json.dumps(details))


async def _one(c, device_id: str):
    r = await c.fetchrow("SELECT * FROM devices WHERE device_id=$1", device_id)
    if not r:
        raise HTTPException(404, "device not found")
    return r


# ---------- device records ----------

@router.get("/devices")
async def list_devices(houseId: str | None = None, houseIds: str | None = None, includeClosed: bool = False,
                       ctx: Ctx = Depends(context)):
    ids = [houseId] if houseId else [h for h in (houseIds or "").split(",") if h]
    for h in ids:
        guard(ctx, h)
    if not ids and ctx.role != "staff":
        raise HTTPException(400, "houseId or houseIds is required")
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            sql = "SELECT * FROM devices WHERE ($1::text[] IS NULL OR house_id = ANY($1::text[]))"
            if not includeClosed:
                sql += " AND status <> 'closed'"
            rows = await c.fetch(sql + " ORDER BY device_id", ids or None)
    return {"items": [_device(r) for r in rows]}


@router.get("/devices/{device_id}")
async def get_device(device_id: str, ctx: Ctx = Depends(context)):
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            return _device(await _one(c, device_id))


@router.post("/devices", status_code=201)
async def create_device(body: dict, ctx: Ctx = Depends(context)):
    for k in ("deviceId", "houseId", "roomId", "type"):
        if not body.get(k):
            raise HTTPException(400, f"{k} is required")
    guard(ctx, body["houseId"])
    vals = {col: _val(k, body[k]) for k, col in COLS.items() if k in body}
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            if body.get("serial") and await c.fetchval("SELECT 1 FROM devices WHERE serial=$1", body["serial"]):
                raise HTTPException(409, "serial already used")
            cols = ["device_id", *vals]
            marks = ", ".join(f"${i + 1}" for i in range(len(cols)))
            await c.execute(f"INSERT INTO devices({', '.join(cols)}) VALUES({marks})", body["deviceId"], *vals.values())
            await _audit(c, ctx, "device.register", body["houseId"],
                         {"deviceId": body["deviceId"], "type": body["type"], "by": body.get("actor")})
            return _device(await _one(c, body["deviceId"]))


@router.patch("/devices/{device_id}")
async def patch_device(device_id: str, body: dict, ctx: Ctx = Depends(context)):
    """Change any stored field. `audit` (optional) names the action to record, e.g. device.update."""
    vals = {col: _val(k, body[k]) for k, col in COLS.items() if k in body and k != "houseId"}
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            r = await _one(c, device_id)
            guard(ctx, r["house_id"])
            if vals:
                sets = ", ".join(f"{col}=${i + 2}" for i, col in enumerate(vals))
                await c.execute(f"UPDATE devices SET {sets} WHERE device_id=$1", device_id, *vals.values())
            if body.get("audit"):
                await _audit(c, ctx, body["audit"], r["house_id"],
                             {"deviceId": device_id, "fields": sorted(k for k in body if k in COLS), "by": body.get("actor"),
                              **({"reason": body["closedReason"]} if body.get("closedReason") else {})})
            return _device(await _one(c, device_id))


@router.patch("/devices-state")
async def patch_states(body: dict, ctx: Ctx = Depends(context)):
    """Batch write of state fields from heartbeats (state, signalDbm, battery, lastSeen, offlineSince, firmware)."""
    if ctx.role != "staff":
        raise HTTPException(403, "forbidden")
    allowed = ("state", "signalDbm", "battery", "lastSeen", "offlineSince", "firmware")
    pool = await pg_pool()
    n = 0
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            for it in body.get("items", []):
                vals = {COLS[k]: _val(k, it[k]) for k in allowed if k in it}
                if not vals:
                    continue
                sets = ", ".join(f"{col}=${i + 2}" for i, col in enumerate(vals))
                n += int((await c.execute(f"UPDATE devices SET {sets} WHERE device_id=$1",
                                          it["deviceId"], *vals.values())).split()[-1])
    return {"updated": n}


# ---------- configuration versions (V6-V8) ----------

def _cfg(r) -> dict:
    cfg = r["config"]
    return {"deviceId": r["device_id"], "version": r["version"], "houseId": r["house_id"],
            "config": json.loads(cfg) if isinstance(cfg, str) else cfg, "state": r["state"],
            "createdBy": r["created_by"], "createdAt": _z(r["created_at"]), "appliedAt": _z(r["applied_at"])}


@router.get("/devices/{device_id}/configs")
async def list_configs(device_id: str, ctx: Ctx = Depends(context)):
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            guard(ctx, (await _one(c, device_id))["house_id"])
            rows = await c.fetch("SELECT * FROM device_configs WHERE device_id=$1 ORDER BY version DESC", device_id)
    return {"items": [_cfg(r) for r in rows]}


@router.post("/devices/{device_id}/configs", status_code=201)
async def add_config(device_id: str, body: dict, ctx: Ctx = Depends(context)):
    """Store a new version (number = last + 1) as pending; earlier pending versions are superseded."""
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            r = await _one(c, device_id)
            guard(ctx, r["house_id"])
            v = (await c.fetchval("SELECT max(version) FROM device_configs WHERE device_id=$1", device_id)
                 or r["config_version"] or 0) + 1
            await c.execute("UPDATE device_configs SET state='superseded' WHERE device_id=$1 AND state='pending'",
                            device_id)
            await c.execute("INSERT INTO device_configs(device_id,version,house_id,config,state,created_by) "
                            "VALUES($1,$2,$3,$4,'pending',$5)", device_id, v, r["house_id"],
                            json.dumps(body.get("config", {})), body.get("actor"))
            await c.execute("UPDATE devices SET config_version=$2, apply_state='pending' WHERE device_id=$1",
                            device_id, v)
            await _audit(c, ctx, "device.config", r["house_id"], {"deviceId": device_id, "version": v,
                                                                   "by": body.get("actor")})
            row = await c.fetchrow("SELECT * FROM device_configs WHERE device_id=$1 AND version=$2", device_id, v)
    return _cfg(row)


@router.patch("/devices/{device_id}/configs/{version}")
async def set_config_state(device_id: str, version: int, body: dict, ctx: Ctx = Depends(context)):
    """The device acknowledged (applied) or refused (failed) a version. Applied also updates the device record."""
    state = body.get("state")
    if state not in ("applied", "failed"):
        raise HTTPException(400, "state must be applied or failed")
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            row = await c.fetchrow("SELECT * FROM device_configs WHERE device_id=$1 AND version=$2", device_id, version)
            if not row:
                raise HTTPException(404, "config version not found")
            guard(ctx, row["house_id"])
            await c.execute("UPDATE device_configs SET state=$3, applied_at=CASE WHEN $3='applied' THEN now() END "
                            "WHERE device_id=$1 AND version=$2", device_id, version, state)
            if state == "applied":
                await c.execute("UPDATE devices SET config=$2, applied_version=$3, apply_state='applied' "
                                "WHERE device_id=$1 AND config_version<=$3", device_id, row["config"], version)
            else:
                await c.execute("UPDATE devices SET apply_state='failed' WHERE device_id=$1 AND config_version=$2",
                                device_id, version)
            row = await c.fetchrow("SELECT * FROM device_configs WHERE device_id=$1 AND version=$2", device_id, version)
    return _cfg(row)


# ---------- command log (V9, V10) ----------

def _cmd(r) -> dict:
    j = lambda v: json.loads(v) if isinstance(v, str) else v  # noqa: E731
    return {"commandId": r["command_id"], "deviceId": r["device_id"], "houseId": r["house_id"], "cmd": r["cmd"],
            "args": j(r["args"]), "status": r["status"], "result": j(r["result"]), "createdBy": r["created_by"],
            "createdAt": _z(r["created_at"]), "expiresAt": _z(r["expires_at"]), "finishedAt": _z(r["finished_at"])}


@router.post("/command-log", status_code=201)
async def add_command(body: dict, ctx: Ctx = Depends(context)):
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            r = await _one(c, body["deviceId"])
            guard(ctx, r["house_id"])
            ttl = int(body.get("ttlSec", 600))
            await c.execute("INSERT INTO device_commands(command_id,device_id,house_id,cmd,args,status,created_by,"
                            "expires_at) VALUES($1,$2,$3,$4,$5,'sent',$6,now() + make_interval(secs => $7))",
                            body["commandId"], body["deviceId"], r["house_id"], body["cmd"],
                            json.dumps(body.get("args", {})), body.get("actor"), ttl)
            await _audit(c, ctx, "device.command", r["house_id"], {"deviceId": body["deviceId"], "cmd": body["cmd"],
                                                                    "commandId": body["commandId"], "by": body.get("actor")})
            return _cmd(await c.fetchrow("SELECT * FROM device_commands WHERE command_id=$1", body["commandId"]))


@router.get("/command-log/{command_id}")
async def get_command(command_id: str, ctx: Ctx = Depends(context)):
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            r = await c.fetchrow("SELECT * FROM device_commands WHERE command_id=$1", command_id)
            if not r:
                raise HTTPException(404, "command not found")
            guard(ctx, r["house_id"])
            return _cmd(r)


@router.patch("/command-log/{command_id}")
async def finish_command(command_id: str, body: dict, ctx: Ctx = Depends(context)):
    """Result of a command: done / failed / expired. A finished command is never changed again."""
    if body.get("status") not in ("done", "failed", "expired"):
        raise HTTPException(400, "status must be done, failed or expired")
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            r = await c.fetchrow("SELECT * FROM device_commands WHERE command_id=$1", command_id)
            if not r:
                raise HTTPException(404, "command not found")
            guard(ctx, r["house_id"])
            if r["status"] == "sent":
                await c.execute("UPDATE device_commands SET status=$2, result=$3, finished_at=now() "
                                "WHERE command_id=$1", command_id, body["status"], json.dumps(body.get("result")))
            return _cmd(await c.fetchrow("SELECT * FROM device_commands WHERE command_id=$1", command_id))


# ---------- telemetry (MongoDB, TTL 14 days) ----------

_tele_ready = False


async def _tele_indexes():
    global _tele_ready
    if _tele_ready:
        return

    def _build():
        col = mdb["device_telemetry"]
        col.create_index("ts", expireAfterSeconds=14 * 24 * 3600)
        col.create_index([("deviceId", 1), ("ts", -1)])
    await run_in_threadpool(_build)
    _tele_ready = True


@router.post("/telemetry", status_code=201)
async def add_telemetry(body: dict, ctx: Ctx = Depends(context)):
    """Batch of heartbeats: {items: [{houseId, deviceId, ts, signalDbm, battery, cpu, firmware, configVersion}]}."""
    items = body.get("items", [])
    for h in {i["houseId"] for i in items}:
        guard(ctx, h)
    await _tele_indexes()
    docs = [{**i, "ts": _ts(i["ts"])} for i in items]
    if docs:
        await run_in_threadpool(mdb["device_telemetry"].insert_many, docs, ordered=False)
    return {"stored": len(docs)}


@router.get("/devices/{device_id}/telemetry")
async def get_telemetry(device_id: str, hours: int = Query(24, ge=1, le=336), ctx: Ctx = Depends(context)):
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            guard(ctx, (await _one(c, device_id))["house_id"])
    since = datetime.now(timezone.utc) - timedelta(hours=hours)

    def _read():
        cur = mdb["device_telemetry"].find({"deviceId": device_id, "ts": {"$gte": since}}, {"_id": 0}).sort("ts", 1)
        return [{**d, "ts": _z(d["ts"].replace(tzinfo=timezone.utc))} for d in cur.limit(5000)]
    return {"items": await run_in_threadpool(_read)}

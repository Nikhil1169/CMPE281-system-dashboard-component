"""Helpers shared by the three stubs: time, event publishing and record -> API (camelCase) mapping."""
import json
from datetime import datetime, timezone

from fastapi import HTTPException

from app.infra.kv import get_redis


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


async def publish(channel: str, ev_type: str, data: dict):
    """Publish an event on a Redis channel (paper Table 11: evt:house:{id}, evt:device:missed, evt:system)."""
    await get_redis().publish(channel, json.dumps({"type": ev_type, "data": data}))


def not_found(what: str):
    raise HTTPException(404, f"{what} not found")


def page(items: list, page_no: int, size: int) -> dict:
    start = (page_no - 1) * size
    return {"items": items[start:start + size], "page": page_no, "size": size, "total": len(items)}


def house_api(r) -> dict:
    return {"houseId": r.house_id, "name": r.name, "ownerId": r.owner_id, "ownerEmail": r.owner_email,
            "addressLine": r.address_line, "city": r.city, "state": r.state, "zip": r.zip,
            "address": f"{r.address_line}, {r.city}, {r.state}", "lat": r.lat, "lng": r.lng,
            "timezone": r.timezone, "residents": r.residents or [], "lifecycle": r.status,
            "version": r.version, "createdAt": r.created_at}


def room_api(r) -> dict:
    return {"roomId": r.room_id, "houseId": r.house_id, "name": r.name, "type": r.type, "floor": r.floor,
            "x": r.x, "y": r.y, "w": r.w, "h": r.h, "audioOn": r.audio_on, "cameraOn": r.camera_on,
            "sensitivity": r.sensitivity, "schedule": r.schedule or [], "version": r.version,
            "applyState": r.apply_state}


def device_api(r) -> dict:
    return {"deviceId": r.device_id, "houseId": r.house_id, "roomId": r.room_id, "type": r.type,
            "name": r.name, "state": r.state, "signalDbm": r.signal_dbm, "lastSeen": r.last_seen,
            "offlineSince": r.offline_since, "x": r.pos_x, "y": r.pos_y, "firmware": r.firmware,
            "config": r.config or {}, "appliedVersion": r.applied_version, "applyState": r.apply_state}


def alert_api(r) -> dict:
    """An alert in the alert monitor's shape (paper Table 38, L1/L2; the real F3 answers the same)."""
    return {"alertId": r.alert_id, "houseId": r.house_id, "roomId": r.room_id, "type": r.type,
            "severity": r.severity, "status": r.status, "count": 1, "confidence": r.confidence,
            "ackBy": r.acknowledged_by, "version": r.version or 1, "createdAt": r.time,
            "updatedAt": r.resolved_at or r.time}

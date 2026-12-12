"""STUB of F3 Alert Tracking and Monitor (teammate's component).

Endpoints from paper Table 12 (F3 rows). alert.created / alert.updated go on evt:house:{id}.
Extra, clearly marked:
  POST /sim/alerts      simulator only: raise a new alert as if the AI had detected it
  GET  /media/{name}    stands in for S3 signed clip/snapshot links (valid 300 s)

Each alert type has its own real recording in stubs/sounds/ (see CREDITS.md there); the alert carries
the clip's exact label so the screen says what the listener will hear.
"""
import hashlib
import hmac
import json
import math
import os
import pathlib
import random
import struct
import time
import wave

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import insert, select, update

from stubs import db
from stubs.common import alert_api, not_found, now_iso, publish

app = FastAPI(title="F3 alert monitor (stub)")
SECRET = os.environ.get("JWT_SECRET", "dev-only-change-me").encode()
MEDIA_DIR = os.environ.get("MEDIA_DIR", "./data/media")
OPEN = ("new", "notified", "acknowledged")

ALERT_TYPES = {  # type -> severity (the AI of F3 decides this; the stub uses a fixed map)
    "glass_break": "emergency", "fall": "emergency", "smoke_alarm": "emergency", "scream": "emergency",
    "door_forced": "security", "window_open": "security", "unknown_voice": "security",
    "water_leak": "safety", "no_motion": "safety", "stove_on": "safety",
    "cough": "info", "door": "info", "tv_loud": "info",
}

SOUNDS_DIR = pathlib.Path(__file__).parent / "sounds"
# type -> {"file", "label", "sources": [{"title", "author", "license", "url"}]}
SOUNDS: dict[str, dict] = json.loads((SOUNDS_DIR / "sounds.json").read_text())


def clip_for(atype: str) -> dict:
    """Signed link, exact label and credit line for the recording that matches this alert type."""
    s = SOUNDS.get(atype)
    if not s:  # unknown type: fall back to the synthetic tone, labelled as such
        return {"clipUrl": sign("clip.wav"), "clipLabel": "Synthetic test tone (no recording for this alert type)",
                "clipCredit": None}
    credit = "; ".join(f"{x['title']} by {x['author']} ({x['license']})" for x in s["sources"])
    return {"clipUrl": sign(s["file"]), "clipLabel": s["label"], "clipCredit": f"Recording: {credit}, via Wikimedia Commons"}


def _ensure_media():
    os.makedirs(MEDIA_DIR, exist_ok=True)
    wav = os.path.join(MEDIA_DIR, "clip.wav")
    if not os.path.exists(wav):  # 2-second synthetic clip
        with wave.open(wav, "w") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            frames = b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * (440 + 300 * (i // 4000 % 2)) * i / 16000)
                                                     * math.exp(-(i % 8000) / 3000))) for i in range(32000))
            w.writeframes(frames)
    svg = os.path.join(MEDIA_DIR, "snapshot.svg")
    if not os.path.exists(svg):
        with open(svg, "w") as f:
            f.write('<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360"><rect width="640" height="360" fill="#1f2328"/>'
                    '<rect x="60" y="80" width="200" height="220" fill="#30363d"/><rect x="320" y="140" width="260" height="160" fill="#2d333b"/>'
                    '<text x="24" y="40" fill="#e6edf3" font-family="monospace" font-size="18">CAM-HALL  snapshot</text></svg>')


def sign(name: str, ttl: int = 300) -> str:
    exp = int(time.time()) + ttl
    sig = hmac.new(SECRET, f"{name}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]
    return f"/media/{name}?exp={exp}&sig={sig}"


@app.get("/media/{name}")
def media(name: str, exp: int, sig: str):
    good = hmac.new(SECRET, f"{name}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(good, sig) or exp < time.time():
        raise HTTPException(403, "Link expired or invalid")
    name = os.path.basename(name)
    path = SOUNDS_DIR / name
    if name.endswith(".mp3") and path.exists():
        return FileResponse(path, media_type="audio/mpeg")
    _ensure_media()
    path = os.path.join(MEDIA_DIR, name)
    if not os.path.exists(path):
        not_found("file")
    return FileResponse(path)


@app.get("/alerts")
def list_alerts(houseId: str | None = None, houseIds: str | None = None, status: str | None = None,
                severity: str | None = None, type: str | None = None, roomId: str | None = None,
                open: bool = False, frm: str | None = Query(None, alias="from"), to: str | None = None,
                page: int = 1, size: int = 50):
    stmt = select(db.alerts)
    if houseId:
        stmt = stmt.where(db.alerts.c.house_id == houseId)
    if houseIds is not None:
        stmt = stmt.where(db.alerts.c.house_id.in_([i for i in houseIds.split(",") if i]))
    if open:
        stmt = stmt.where(db.alerts.c.status.in_(OPEN))
    if status:
        stmt = stmt.where(db.alerts.c.status.in_(status.split(",")))
    if severity:
        stmt = stmt.where(db.alerts.c.severity.in_(severity.split(",")))
    if type:
        stmt = stmt.where(db.alerts.c.type.in_(type.split(",")))
    if roomId:
        stmt = stmt.where(db.alerts.c.room_id == roomId)
    if frm:
        stmt = stmt.where(db.alerts.c.time >= frm)
    if to:
        stmt = stmt.where(db.alerts.c.time < to)
    with db.engine.begin() as c:
        rows = c.execute(stmt.order_by(db.alerts.c.time.desc())).all()
    size = min(size, 5000)
    items = [alert_api(r) for r in rows]
    return {"items": items[(page - 1) * size: page * size], "page": page, "size": size, "total": len(items)}


@app.get("/alerts/{alert_id}")
def get_alert(alert_id: str):
    with db.engine.begin() as c:
        r = c.execute(select(db.alerts).where(db.alerts.c.alert_id == alert_id)).first()
    if not r:
        not_found("alert")
    a = alert_api(r)
    a.update(clip_for(r.type))
    a["snapshotUrl"] = sign("snapshot.svg") if r.type in ("door_forced", "unknown_voice", "fall") else None
    a["timeline"] = [{"ts": r.time, "event": "detected", "by": "ai"}]
    if r.status != "new":
        a["timeline"].append({"ts": r.time, "event": "notified", "by": "notifier"})
    if r.acknowledged_by:
        a["timeline"].append({"ts": r.resolved_at or r.time, "event": r.status, "by": r.acknowledged_by})
    return a


@app.patch("/alerts/{alert_id}")
async def patch_alert(alert_id: str, request: Request):
    b = await request.json()
    status, by = b["status"], b.get("by")
    if status not in ("acknowledged", "resolved", "false_alarm"):
        raise HTTPException(400, "bad status")
    with db.engine.begin() as c:
        r = c.execute(select(db.alerts).where(db.alerts.c.alert_id == alert_id)).first()
        if not r:
            not_found("alert")
        vals = {"status": status, "updated_by": by}
        if status == "acknowledged":
            vals["acknowledged_by"] = by
        else:
            vals["resolved_at"] = now_iso()
            if not r.acknowledged_by:
                vals["acknowledged_by"] = by
        c.execute(update(db.alerts).where(db.alerts.c.alert_id == alert_id).values(**vals))
        r = c.execute(select(db.alerts).where(db.alerts.c.alert_id == alert_id)).first()
    await publish(f"evt:house:{r.house_id}", "alert.updated",
                  {"alertId": r.alert_id, "houseId": r.house_id, "roomId": r.room_id, "status": r.status,
                   "severity": r.severity, "type": r.type, "by": by})
    return alert_api(r)


@app.get("/ai/models")
def ai_models():
    return {"items": [
        {"name": "sound-event-v3", "state": "serving", "latencyMs": random.randint(110, 190),
         "errorRate": round(random.uniform(0.002, 0.012), 4), "version": "3.2.1"},
        {"name": "fall-detect-v2", "state": "serving", "latencyMs": random.randint(150, 260),
         "errorRate": round(random.uniform(0.004, 0.02), 4), "version": "2.0.4"},
    ]}


DEFAULT_RULES = {"notifyEmergency": ["sms", "email", "push"], "notifySecurity": ["push", "email"],
                 "notifySafety": ["push"], "quietHours": {"from": "22:00", "to": "07:00"}, "minConfidence": 0.7}


@app.get("/houses/{house_id}/alert-rules")
def get_rules(house_id: str):
    with db.engine.begin() as c:
        r = c.execute(select(db.alert_rules).where(db.alert_rules.c.house_id == house_id)).first()
    return r.rules if r else DEFAULT_RULES


@app.put("/houses/{house_id}/alert-rules")
async def put_rules(house_id: str, request: Request):
    b = await request.json()
    with db.engine.begin() as c:
        c.execute(db.alert_rules.delete().where(db.alert_rules.c.house_id == house_id))
        c.execute(insert(db.alert_rules).values(house_id=house_id, rules=b))
    return b


@app.post("/sim/alerts", status_code=201)
async def sim_alert(request: Request):
    """Simulator only: create an alert as if the AI detected it, then publish alert.created."""
    b = await request.json()
    atype = b.get("type", "glass_break")
    sev = b.get("severity") or ALERT_TYPES.get(atype, "info")
    with db.engine.begin() as c:
        aid = f"A-{random.randint(90000, 99999)}"
        while c.execute(select(db.alerts).where(db.alerts.c.alert_id == aid)).first():
            aid = f"A-{random.randint(90000, 99999)}"
        c.execute(insert(db.alerts).values(alert_id=aid, house_id=b["houseId"], room_id=b["roomId"], type=atype,
                                           severity=sev, status="notified", time=now_iso(),
                                           confidence=round(random.uniform(0.75, 0.98), 2)))
        r = c.execute(select(db.alerts).where(db.alerts.c.alert_id == aid)).first()
    await publish(f"evt:house:{r.house_id}", "alert.created",
                  {"alertId": r.alert_id, "houseId": r.house_id, "roomId": r.room_id, "type": r.type,
                   "severity": r.severity, "status": r.status, "time": r.time})
    return alert_api(r)

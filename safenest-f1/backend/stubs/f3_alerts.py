"""STUB of F3 Alert Tracking and Monitor. The real service is safenest-f3/ (F3_URL=http://f3:8000).

Same contract as the real one (paper Table 38): L1 GET /alerts (one value per filter, pages of at most 200),
L2 detail with history and a signed clipUrl, L3 PATCH {action, version} with the Table 45 transitions and 409 on a
stale version, L5 GET /alerts/open?houseIds=, L6/L7 alert rules with a version and the service limits, L10 AI models,
L12 /health. Like the real one it scopes answers by the dashboard's service token (aud "f3": role and houses); a call
without a token is treated as the service role (the stub is lenient here, the real F3 answers 401).
alert.created / alert.updated go on evt:house:{id}. Extra, clearly marked:
  POST /sim/alerts      simulator only: raise a new alert as if the AI had detected it
  GET  /media/{name}    stands in for S3 signed snapshot links (valid 300 s)
"""
import hashlib
import hmac
import math
import os
import random
import struct
import time
import wave

import jwt
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import insert, select, update

from stubs import db
from stubs.common import alert_api, not_found, now_iso, publish

app = FastAPI(title="F3 alert monitor (stub)")
SECRET = os.environ.get("JWT_SECRET", "dev-only-change-me").encode()
MEDIA_DIR = os.environ.get("MEDIA_DIR", "./data/media")
OPEN = ("new", "notified", "escalated", "acknowledged")
CLOSED = ("resolved", "false_alarm")
# Table 45: action -> (allowed from, new status)
TRANSITIONS = {"acknowledge": ({"new", "notified", "escalated"}, "acknowledged"),
               "resolve": ({"acknowledged"}, "resolved"),
               "falseAlarm": ({"notified", "escalated", "acknowledged"}, "false_alarm")}

ALERT_TYPES = {  # type -> severity (the AI of F3 decides this; the stub uses a fixed map)
    "glass_break": "emergency", "fall": "emergency", "smoke_alarm": "emergency", "scream": "emergency",
    "door_forced": "security", "window_open": "security", "unknown_voice": "security",
    "water_leak": "safety", "no_motion": "safety", "stove_on": "safety",
    "cough": "info", "door": "info", "tv_loud": "info",
}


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
    _ensure_media()
    path = os.path.join(MEDIA_DIR, os.path.basename(name))
    if not os.path.exists(path):
        not_found("file")
    return FileResponse(path)


# ---------------- the dashboard's service token ----------------
def _claims(request: Request) -> dict | None:
    h = request.headers.get("authorization", "")
    if not h.lower().startswith("bearer "):
        return None
    try:
        return jwt.decode(h[7:], SECRET, algorithms=["HS256"], audience="f3")
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid token")


def scope(request: Request) -> list[str] | None:
    """House scope of the caller; None means every house (staff, service, or no token)."""
    c = _claims(request)
    if c is None or c.get("role") in ("staff", "service"):
        return None
    return list(c.get("houses") or [])


def guard(request: Request, house_id: str):
    allowed = scope(request)
    if allowed is not None and house_id not in allowed:
        raise HTTPException(403, "Owners may only access their own houses")


def clip_token(alert_id: str, ttl: int = 300) -> str:
    exp = int(time.time()) + ttl
    return f"{exp}.{hmac.new(SECRET, f'clip:{alert_id}:{exp}'.encode(), hashlib.sha256).hexdigest()[:32]}"


# ---------------- L12, L1, L5, L2, L3 ----------------
@app.get("/health")
def health():
    return {"status": "ok", "deps": {"db": "up", "models": "up"}, "queueDepth": 0}


@app.get("/alerts")
def list_alerts(request: Request, houseId: str | None = None, status: str | None = None,
                severity: str | None = None, type: str | None = None,
                frm: str | None = Query(None, alias="from"), to: str | None = None,
                page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200)):
    """L1. One value per filter, like the real F3."""
    stmt = select(db.alerts)
    allowed = scope(request)
    if allowed is not None:
        stmt = stmt.where(db.alerts.c.house_id.in_(allowed))
    if houseId:
        guard(request, houseId)
        stmt = stmt.where(db.alerts.c.house_id == houseId)
    if status:
        stmt = stmt.where(db.alerts.c.status == status)
    if severity:
        stmt = stmt.where(db.alerts.c.severity == severity)
    if type:
        stmt = stmt.where(db.alerts.c.type == type)
    if frm:
        stmt = stmt.where(db.alerts.c.time >= frm)
    if to:
        stmt = stmt.where(db.alerts.c.time <= to)
    with db.engine.begin() as c:
        rows = c.execute(stmt.order_by(db.alerts.c.time.desc())).all()
    items = [alert_api(r) for r in rows]
    return {"items": items[(page - 1) * size: page * size], "page": page, "size": size, "total": len(items)}


@app.get("/alerts/open")
def open_alerts(request: Request, houseIds: str | None = None):
    """L5: open alerts of the given houses (dashboard map colors)."""
    wanted = [h for h in (houseIds or "").split(",") if h]
    for h in wanted:
        guard(request, h)
    stmt = select(db.alerts).where(db.alerts.c.status.in_(OPEN))
    allowed = scope(request)
    if wanted:
        stmt = stmt.where(db.alerts.c.house_id.in_(wanted))
    elif allowed is not None:
        stmt = stmt.where(db.alerts.c.house_id.in_(allowed))
    with db.engine.begin() as c:
        rows = c.execute(stmt.order_by(db.alerts.c.time.desc())).all()
    return {"items": [alert_api(r) for r in rows]}


@app.get("/alerts/{alert_id}")
def get_alert(alert_id: str, request: Request):
    with db.engine.begin() as c:
        r = c.execute(select(db.alerts).where(db.alerts.c.alert_id == alert_id)).first()
    if not r:
        not_found("alert")
    guard(request, r.house_id)
    a = alert_api(r)
    a["clipUrl"] = f"/alerts/{alert_id}/clip?token={clip_token(alert_id)}"
    a["snapshotUrl"] = sign("snapshot.svg") if r.type in ("door_forced", "unknown_voice", "fall") else None
    a["modelVersion"] = "stub-classifier"
    a["history"] = []
    if r.status != "new":
        a["history"].append({"ts": r.time, "action": "notify", "actor": "system", "detail": ""})
    if r.acknowledged_by:
        a["history"].append({"ts": r.resolved_at or r.time,
                             "action": {"acknowledged": "acknowledge", "resolved": "resolve",
                                        "false_alarm": "falseAlarm"}.get(r.status, r.status),
                             "actor": r.acknowledged_by, "detail": ""})
    return a


@app.get("/alerts/{alert_id}/clip")
def get_clip(alert_id: str, token: str):
    try:
        exp, sig = token.split(".", 1)
        good = hmac.new(SECRET, f"clip:{alert_id}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]
        ok = hmac.compare_digest(good, sig) and int(exp) >= time.time()
    except ValueError:
        ok = False
    if not ok:
        raise HTTPException(401, "Invalid or expired clip token")
    _ensure_media()
    return FileResponse(os.path.join(MEDIA_DIR, "clip.wav"), media_type="audio/wav")


@app.patch("/alerts/{alert_id}")
async def patch_alert(alert_id: str, request: Request):
    """L3 {action, version, note}: Table 45 transitions, 409 on a stale version or a refused transition."""
    b = await request.json()
    action, version = b.get("action"), b.get("version")
    if action not in TRANSITIONS or not isinstance(version, int):
        raise HTTPException(422, "action must be acknowledge | resolve | falseAlarm, with the version")
    claims = _claims(request) or {}
    by = claims.get("name") or claims.get("email") or "service"
    with db.engine.begin() as c:
        r = c.execute(select(db.alerts).where(db.alerts.c.alert_id == alert_id)).first()
        if not r:
            not_found("alert")
        guard(request, r.house_id)
        if (r.version or 1) != version:
            raise HTTPException(409, "This alert was changed by someone else. Reload and try again.")
        allowed_from, new_status = TRANSITIONS[action]
        if r.status in CLOSED:
            raise HTTPException(409, "closed alerts are read-only")
        if r.status not in allowed_from:
            raise HTTPException(409, f"illegal transition {r.status} -> {action}")
        vals = {"status": new_status, "updated_by": by, "version": (r.version or 1) + 1}
        if action == "acknowledge":
            vals["acknowledged_by"] = by
        else:
            vals["resolved_at"] = now_iso()
        c.execute(update(db.alerts).where(db.alerts.c.alert_id == alert_id).values(**vals))
        r = c.execute(select(db.alerts).where(db.alerts.c.alert_id == alert_id)).first()
    await publish(f"evt:house:{r.house_id}", "alert.updated", alert_api(r))
    return alert_api(r)


# ---------------- L10 AI models (the real F3 answers a list) ----------------
@app.get("/ai/models")
def ai_models():
    return [
        {"id": "M-A", "name": "sound-event-v3", "version": "3.2.1", "task": "sound-event classification",
         "status": "Active", "isActive": True, "avgLatencyMs": random.randint(110, 190),
         "errorRate": round(random.uniform(0.002, 0.012), 4), "accuracy": 0.93},
        {"id": "M-B", "name": "fall-detect-v2", "version": "2.0.4", "task": "fall detection",
         "status": "Registered", "isActive": False, "avgLatencyMs": random.randint(150, 260),
         "errorRate": round(random.uniform(0.004, 0.02), 4), "accuracy": 0.9},
    ]


# ---------------- L6/L7 alert rules: same defaults and service limits as the real F3 ----------------
DEFAULT_RULES = [
    {"label": "fall", "severity": "emergency", "minConfidence": 0.8, "ackTimeoutSec": 120},
    {"label": "scream", "severity": "emergency", "minConfidence": 0.8, "ackTimeoutSec": 120},
    {"label": "glass_break", "severity": "emergency", "minConfidence": 0.7, "ackTimeoutSec": 120},
    {"label": "door_open", "severity": "security", "minConfidence": 0.75, "ackTimeoutSec": 180},
    {"label": "cough", "severity": "safety", "minConfidence": 0.85, "ackTimeoutSec": 600},
    {"label": "call_for_help", "severity": "safety", "minConfidence": 0.8, "ackTimeoutSec": 300},
    {"label": "unknown_voice", "severity": "security", "minConfidence": 0.8, "ackTimeoutSec": 180},
    {"label": "long_silence", "severity": "safety", "minConfidence": 0.8, "ackTimeoutSec": 600},
]


def _default_rules(house_id: str) -> dict:
    return {"houseId": house_id, "version": 1, "quietStart": "22:00", "quietEnd": "07:00", "quietHoursEnabled": False,
            "tz": "America/Los_Angeles", "subscriptionActive": True,
            "rules": [{**r, "enabled": True, "highMark": 0.85, "channels": ["push", "sms", "email"],
                       "firstContact": "priority 1"} for r in DEFAULT_RULES]}


def _limit_error(rules: list[dict]) -> str | None:
    for r in rules:
        sev, conf, tmo = r.get("severity"), float(r.get("minConfidence", 0.8)), int(r.get("ackTimeoutSec", 300))
        if sev not in ("emergency", "security", "safety", "info"):
            return f"unknown severity {sev}"
        if sev == "emergency" and not r.get("enabled", True):
            return "emergency rules cannot be disabled"
        if conf < 0.5:
            return "min confidence floor is 0.5"
        if conf > 1:
            return "confidence values must be between 0 and 1"
        if sev == "emergency" and not r.get("channels"):
            return "emergency rules need at least one channel"
        if not 10 <= tmo <= 3600:
            return "acknowledge timeout must be between 10 and 3600 seconds"
        if sev == "emergency" and tmo > 300:
            return "emergency acknowledge timeout cannot exceed 300 seconds"
    return None


@app.get("/houses/{house_id}/alert-rules")
def get_rules(house_id: str, request: Request):
    guard(request, house_id)
    with db.engine.begin() as c:
        r = c.execute(select(db.alert_rules).where(db.alert_rules.c.house_id == house_id)).first()
    return r.rules if r else _default_rules(house_id)


@app.put("/houses/{house_id}/alert-rules")
async def put_rules(house_id: str, request: Request):
    guard(request, house_id)
    b = await request.json()
    current = get_rules(house_id, request)
    if b.get("version") != current["version"]:
        raise HTTPException(409, f"These rules were changed by someone else (now version {current['version']}). "
                                 "Reload and try again.")
    err = _limit_error(b.get("rules", []))
    if err:
        raise HTTPException(400, err)
    by_label = {r["label"]: r for r in b.get("rules", [])}
    saved = {**current, "version": current["version"] + 1,
             "rules": [{**r, **{k: v for k, v in by_label.get(r["label"], {}).items() if k != "label"}}
                       for r in current["rules"]]}
    for k in ("quietStart", "quietEnd", "quietHoursEnabled"):
        if b.get(k) is not None:
            saved[k] = b[k]
    with db.engine.begin() as c:
        c.execute(db.alert_rules.delete().where(db.alert_rules.c.house_id == house_id))
        c.execute(insert(db.alert_rules).values(house_id=house_id, rules=saved))
    return saved


# ---------------- simulator hook (stub only; with the real F3 the simulator posts events to /events) ----------------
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
                                           confidence=round(random.uniform(0.75, 0.98), 2), version=1))
        r = c.execute(select(db.alerts).where(db.alerts.c.alert_id == aid)).first()
    await publish(f"evt:house:{r.house_id}", "alert.created", alert_api(r))
    return alert_api(r)


# ---------------- the rest of F3's API used by the dashboard's F3 screens (small stand-ins) ----------------
_NOTES: dict[str, list[dict]] = {}
_MODELS_STATE = {"M-A": "Active", "M-B": "Registered"}
_RUNTIME = {"aiOutage": False}


@app.get("/alerts/{alert_id}/notifications")
def notifications(alert_id: str, request: Request):
    get_alert(alert_id, request)
    return _NOTES.get(alert_id, [])


@app.post("/alerts/{alert_id}/escalate", status_code=202)
async def escalate(alert_id: str, request: Request):
    b = await request.json()
    with db.engine.begin() as c:
        r = c.execute(select(db.alerts).where(db.alerts.c.alert_id == alert_id)).first()
        if not r:
            not_found("alert")
        guard(request, r.house_id)
        if r.status in CLOSED:
            raise HTTPException(409, "alert is already closed")
        if (r.version or 1) != b.get("version", r.version or 1):
            raise HTTPException(409, "This alert was changed by someone else. Reload and try again.")
        c.execute(update(db.alerts).where(db.alerts.c.alert_id == alert_id)
                  .values(status="escalated", version=(r.version or 1) + 1))
        r = c.execute(select(db.alerts).where(db.alerts.c.alert_id == alert_id)).first()
    note = {"id": len(_NOTES.get(alert_id, [])) + 1, "channel": "sms", "status": "sent", "sentAt": now_iso(),
            "contact": "SafeNest Care Center" if b.get("target") != "family" else "next contact", "priority": 2,
            "detail": f"manual escalation ({b.get('target', 'family')})", "link": None}
    _NOTES.setdefault(alert_id, []).append(note)
    await publish(f"evt:house:{r.house_id}", "alert.updated", alert_api(r))
    return {"notificationIds": [note["id"]], "target": b.get("target", "family"), "alert": alert_api(r)}


@app.post("/ai/models/{model_id}/evaluate")
def evaluate(model_id: str):
    return {"id": model_id, "started": True, "message": "evaluation running"}


@app.post("/ai/models/{model_id}/deploy")
async def deploy(model_id: str, request: Request):
    b = await request.json()
    if b.get("action") == "rollback":
        _MODELS_STATE.update({"M-A": "Active", "M-B": "Retired"})
        return {"id": "M-A", "status": "Active"}
    _MODELS_STATE.update({k: ("Active" if k == model_id else "Retired") for k in _MODELS_STATE})
    return {"id": model_id, "status": "Active"}


@app.get("/houses/{house_id}/patterns")
def patterns(house_id: str, request: Request):
    guard(request, house_id)
    typical = [0, 0, 0, 0, 0, 1, 2, 4, 5, 4, 3, 4, 5, 3, 3, 4, 5, 6, 4, 3, 2, 1, 0, 0]
    return {"houseId": house_id, "day": now_iso()[:10], "localHour": 12, "baselineDays": 14,
            "baseline": [float(v) for v in typical], "today": typical[:13] + [0] * 11, "deviationScore": 0.12,
            "recentScores": [{"day": "yesterday", "score": 0.1}], "enough": True}


@app.post("/patterns/run")
def patterns_run(request: Request, houseId: str | None = None):
    if houseId:
        guard(request, houseId)
    return {"created": []}


@app.get("/config/features")
def features():
    return {"MODEL_ADAPTER": "stub", "aiOutage": _RUNTIME["aiOutage"], "ENABLE_CLOUD_DEPLOY": False,
            "NOTIFIER": "log", "escalationTimeoutSec": 20, "promptVersion": "v1"}


@app.get("/audit")
def audit_list(limit: int = 15):
    return []


@app.post("/sim/scenario")
async def sim_scenario(name: str):
    atype = {"glass": "glass_break", "fall": "fall", "cough": "cough", "cough_night": "cough"}.get(name, "cough")
    with db.engine.begin() as c:
        room = c.execute(select(db.rooms.c.room_id).where(db.rooms.c.house_id == "H-1042",
                                                         db.rooms.c.type == "kitchen")).scalar()
    class _R:  # minimal request stand-in for sim_alert
        async def json(self):
            return {"houseId": "H-1042", "roomId": room, "type": atype}
    a = await sim_alert(_R())
    return {"eventId": f"E-{random.randint(1000, 9999)}", "status": "classified", "label": atype, "confidence": 0.9,
            "reason": "stub", "alertId": a["alertId"], "modelVersion": "stub-classifier", "latencyMs": 1,
            "duplicate": False}


@app.post("/sim/outage")
async def sim_outage(request: Request):
    _RUNTIME["aiOutage"] = bool((await request.json()).get("on"))
    return {"aiOutage": _RUNTIME["aiOutage"]}

"""STUB of F4 System Database Management (teammate's component).

Implements only the endpoints the dashboard uses (paper Table 12, F4 rows), plus contacts and
subscriptions for the settings page. Replace with the real service by changing F4_URL.
"""
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, HTTPException, Query, Request
from sqlalchemy import delete, insert, select, update

from stubs import db
from stubs.common import house_api, not_found, now_iso, page, room_api

app = FastAPI(title="F4 data management (stub)")


def _conn():
    return db.engine.begin()


# ---------------- users ----------------
@app.get("/users")
def get_user_by_email(email: str):
    with _conn() as c:
        r = c.execute(select(db.users).where(db.users.c.email == email.lower())).first()
    if not r:
        not_found("user")
    return {"id": r.user_id, "name": r.name, "email": r.email, "role": r.role,
            "pwHash": r.pw_hash, "houseIds": r.house_ids or []}


@app.get("/users/{user_id}")
def get_user(user_id: str):
    with _conn() as c:
        r = c.execute(select(db.users).where(db.users.c.user_id == user_id)).first()
    if not r:
        not_found("user")
    return {"id": r.user_id, "name": r.name, "email": r.email, "role": r.role, "houseIds": r.house_ids or []}


@app.put("/users/{user_id}/password")
async def set_password(user_id: str, request: Request):
    b = await request.json()
    with _conn() as c:
        c.execute(update(db.users).where(db.users.c.user_id == user_id).values(pw_hash=b["pwHash"]))
    return {"ok": True}


# ---------------- houses ----------------
@app.get("/houses")
def list_houses(ids: str | None = None, bbox: str | None = None, q: str | None = None,
                includeClosed: bool = False, page_no: int = Query(1, alias="page"), size: int = 500):
    stmt = select(db.houses)
    if not includeClosed:
        stmt = stmt.where(db.houses.c.status == "active")
    if ids is not None:
        id_list = [i for i in ids.split(",") if i]
        stmt = stmt.where(db.houses.c.house_id.in_(id_list))
    with _conn() as c:
        rows = c.execute(stmt.order_by(db.houses.c.house_id)).all()
    items = [house_api(r) for r in rows]
    if bbox:
        mnx, mny, mxx, mxy = [float(v) for v in bbox.split(",")]
        items = [h for h in items if mnx <= h["lng"] <= mxx and mny <= h["lat"] <= mxy]
    if q:
        ql = q.lower()
        items = [h for h in items if ql in h["name"].lower() or ql in h["address"].lower()]
    return page(items, page_no, min(size, 500))


@app.get("/houses/{house_id}")
def get_house(house_id: str):
    with _conn() as c:
        r = c.execute(select(db.houses).where(db.houses.c.house_id == house_id)).first()
    if not r:
        not_found("house")
    return house_api(r)


@app.post("/houses", status_code=201)
async def create_house(request: Request):
    b = await request.json()
    with _conn() as c:
        dup = c.execute(select(db.houses).where(
            db.houses.c.address_line.ilike(b["addressLine"]), db.houses.c.zip == b["zip"],
            db.houses.c.status == "active")).first()
        if dup:
            raise HTTPException(409, "A home at this address already exists")
        n = c.execute(select(db.houses.c.house_id)).all()
        hid = f"H-{1000 + len(n) + 1}"
        owner = c.execute(select(db.users).where(db.users.c.email == (b.get("ownerEmail") or "").lower())).first()
        c.execute(insert(db.houses).values(
            house_id=hid, name=b["name"], owner_id=owner.user_id if owner else None,
            owner_email=b.get("ownerEmail"), address_line=b["addressLine"], city=b["city"], state=b["state"],
            zip=b["zip"], lat=b["lat"], lng=b["lng"], timezone=b.get("timezone", "America/Los_Angeles"),
            residents=b.get("residents", []), status="active", version=1, created_at=now_iso()))
        if owner:
            c.execute(update(db.users).where(db.users.c.user_id == owner.user_id)
                      .values(house_ids=(owner.house_ids or []) + [hid]))
        for i, ct in enumerate(b.get("contacts", [])):
            c.execute(insert(db.contacts).values(house_id=hid, name=ct["name"], type=ct.get("type", "family"),
                                                 phone=ct.get("phone", ""), email=ct.get("email", ""),
                                                 priority=ct.get("priority", i + 1)))
        r = c.execute(select(db.houses).where(db.houses.c.house_id == hid)).first()
    return house_api(r)


@app.put("/houses/{house_id}")
async def update_house(house_id: str, request: Request):
    b = await request.json()
    fields = {"name": "name", "addressLine": "address_line", "city": "city", "state": "state", "zip": "zip",
              "lat": "lat", "lng": "lng", "timezone": "timezone", "residents": "residents", "ownerEmail": "owner_email"}
    with _conn() as c:
        r = c.execute(select(db.houses).where(db.houses.c.house_id == house_id)).first()
        if not r:
            not_found("house")
        if b.get("version") != r.version:
            raise HTTPException(409, "The record was changed by someone else")
        vals = {col: b[k] for k, col in fields.items() if k in b}
        vals["version"] = r.version + 1
        c.execute(update(db.houses).where(db.houses.c.house_id == house_id).values(**vals))
        r = c.execute(select(db.houses).where(db.houses.c.house_id == house_id)).first()
    return house_api(r)


@app.delete("/houses/{house_id}", status_code=204)
def close_house(house_id: str, reason: str):
    """Closing = status change; the data stay until retention ends (paper H5)."""
    with _conn() as c:
        r = c.execute(select(db.houses).where(db.houses.c.house_id == house_id)).first()
        if not r:
            not_found("house")
        c.execute(update(db.houses).where(db.houses.c.house_id == house_id)
                  .values(status="closed", close_reason=reason, version=r.version + 1))


# ---------------- rooms ----------------
@app.get("/houses/{house_id}/rooms")
def get_rooms(house_id: str, floor: int | None = None):
    stmt = select(db.rooms).where(db.rooms.c.house_id == house_id)
    if floor is not None:
        stmt = stmt.where(db.rooms.c.floor == floor)
    with _conn() as c:
        rows = c.execute(stmt.order_by(db.rooms.c.room_id)).all()
    return {"items": [room_api(r) for r in rows]}


@app.put("/houses/{house_id}/rooms")
async def put_rooms(house_id: str, request: Request):
    """Save layout (x, y, w, h, floor) or profile fields of several rooms."""
    b = await request.json()
    cols = {"floor": "floor", "x": "x", "y": "y", "w": "w", "h": "h", "name": "name", "type": "type",
            "audioOn": "audio_on", "cameraOn": "camera_on", "sensitivity": "sensitivity",
            "schedule": "schedule", "version": "version", "applyState": "apply_state"}
    with _conn() as c:
        for rm in b.get("rooms", []):
            vals = {col: rm[k] for k, col in cols.items() if k in rm}
            exists = c.execute(select(db.rooms.c.room_id).where(db.rooms.c.room_id == rm["roomId"])).first()
            if exists:
                c.execute(update(db.rooms).where(db.rooms.c.room_id == rm["roomId"]).values(**vals))
            else:
                c.execute(insert(db.rooms).values(room_id=rm["roomId"], house_id=house_id, **vals))
        rows = c.execute(select(db.rooms).where(db.rooms.c.house_id == house_id)).all()
    return {"items": [room_api(r) for r in rows]}


# ---------------- contacts and subscriptions ----------------
@app.get("/houses/{house_id}/contacts")
def get_contacts(house_id: str):
    with _conn() as c:
        rows = c.execute(select(db.contacts).where(db.contacts.c.house_id == house_id)
                         .order_by(db.contacts.c.priority)).all()
    return {"items": [{"name": r.name, "type": r.type, "phone": r.phone, "email": r.email,
                       "priority": r.priority} for r in rows]}


@app.put("/houses/{house_id}/contacts")
async def put_contacts(house_id: str, request: Request):
    b = await request.json()
    with _conn() as c:
        c.execute(delete(db.contacts).where(db.contacts.c.house_id == house_id))
        for ct in b.get("contacts", []):
            c.execute(insert(db.contacts).values(house_id=house_id, name=ct["name"], type=ct["type"],
                                                 phone=ct.get("phone", ""), email=ct.get("email", ""),
                                                 priority=ct.get("priority", 1)))
    return get_contacts(house_id)


def _sub_api(r):
    return {"subId": r.sub_id, "serviceType": r.service_type, "plan": r.plan, "status": r.status,
            "start": r.start, "end": r.end}


@app.get("/houses/{house_id}/subscriptions")
def get_subs(house_id: str):
    with _conn() as c:
        rows = c.execute(select(db.subscriptions).where(db.subscriptions.c.house_id == house_id)).all()
    return {"items": [_sub_api(r) for r in rows]}


@app.post("/houses/{house_id}/subscriptions", status_code=201)
async def add_sub(house_id: str, request: Request):
    b = await request.json()
    with _conn() as c:
        active = c.execute(select(db.subscriptions).where(
            db.subscriptions.c.house_id == house_id, db.subscriptions.c.service_type == b["serviceType"],
            db.subscriptions.c.status == "active")).first()
        if active:
            raise HTTPException(409, "This service is already active")
        sid = "S-" + uuid.uuid4().hex[:6].upper()
        c.execute(insert(db.subscriptions).values(sub_id=sid, house_id=house_id, service_type=b["serviceType"],
                                                  plan=b.get("plan", "standard"), status="active",
                                                  start=now_iso()[:10], end=None))
        r = c.execute(select(db.subscriptions).where(db.subscriptions.c.sub_id == sid)).first()
    return _sub_api(r)


@app.delete("/houses/{house_id}/subscriptions/{sub_id}", status_code=204)
def cancel_sub(house_id: str, sub_id: str):
    """The service ends at the end of the billing month (paper D10)."""
    now = datetime.now(timezone.utc)
    end = (now.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    with _conn() as c:
        r = c.execute(select(db.subscriptions).where(db.subscriptions.c.sub_id == sub_id,
                                                     db.subscriptions.c.house_id == house_id)).first()
        if not r:
            not_found("subscription")
        c.execute(update(db.subscriptions).where(db.subscriptions.c.sub_id == sub_id)
                  .values(status="cancelled", end=end.date().isoformat()))


# ---------------- billing ----------------
PLAN_PRICE = {"basic": 9.0, "standard": 19.0, "premium": 39.0}


@app.get("/billing/{house_id}")
def billing(house_id: str, month: str | None = None):
    month = month or now_iso()[:7]
    with _conn() as c:
        subs = c.execute(select(db.subscriptions).where(db.subscriptions.c.house_id == house_id)).all()
        n_alerts = len(c.execute(select(db.alerts.c.alert_id).where(
            db.alerts.c.house_id == house_id, db.alerts.c.time.like(f"{month}%"))).all())
    active = [s for s in subs if s.status == "active"]
    amount = round(sum(PLAN_PRICE.get(s.plan, 19.0) for s in active), 2)
    plan = ", ".join(f"{s.service_type} ({s.plan})" for s in active) or "none"
    y, m = [int(v) for v in month.split("-")]
    invoices = []
    for k in range(1, 4):
        mm, yy = m - k, y
        while mm <= 0:
            mm += 12
            yy -= 1
        invoices.append({"invoiceId": f"INV-{house_id[2:]}-{yy}{mm:02d}", "month": f"{yy}-{mm:02d}",
                         "amount": amount, "status": "paid"})
    return {"plan": plan, "month": month,
            "usage": {"clips": n_alerts, "alerts": n_alerts, "storageMb": round(n_alerts * 1.8, 1)},
            "amount": amount, "invoices": invoices}


# ---------------- events and rollups (charts) ----------------
@app.get("/events")
def events(houseId: str | None = None, frm: str | None = Query(None, alias="from"), to: str | None = None):
    """Activity events. In the stub, the event log is the alert history shared with the F3 stub."""
    stmt = select(db.alerts)
    if houseId:
        stmt = stmt.where(db.alerts.c.house_id == houseId)
    if frm:
        stmt = stmt.where(db.alerts.c.time >= frm)
    if to:
        stmt = stmt.where(db.alerts.c.time < to)
    with _conn() as c:
        rows = c.execute(stmt).all()
    return {"items": [{"houseId": r.house_id, "roomId": r.room_id, "type": r.type,
                       "severity": r.severity, "time": r.time} for r in rows]}


@app.get("/rollups")
def get_rollups(step: str = "hour", houseId: str | None = None, frm: str | None = Query(None, alias="from"), to: str | None = None):
    stmt = select(db.stats_rollups).where(db.stats_rollups.c.step == step)
    if houseId:
        stmt = stmt.where(db.stats_rollups.c.house_id == houseId)
    if frm:
        stmt = stmt.where(db.stats_rollups.c.start >= frm)
    if to:
        stmt = stmt.where(db.stats_rollups.c.start < to)
    with _conn() as c:
        rows = c.execute(stmt.order_by(db.stats_rollups.c.start)).all()
    return {"items": [r.doc for r in rows]}


@app.post("/rollups")
async def save_rollups(request: Request):
    """Upsert rollup documents (paper Fig. 23 shape, _id = houseId:start)."""
    b = await request.json()
    with _conn() as c:
        for d in b.get("items", []):
            c.execute(delete(db.stats_rollups).where(db.stats_rollups.c.id == d["_id"]))
            c.execute(insert(db.stats_rollups).values(id=d["_id"], house_id=d["houseId"], step=d["step"],
                                                      start=d["start"], doc=d))
    return {"saved": len(b.get("items", []))}


@app.get("/db/health")
def db_health():
    try:
        with _conn() as c:
            n = len(c.execute(select(db.houses.c.house_id)).all())
        return {"postgres": "up", "mongo": "n/a (rollups in postgres)", "houses": n,
                "engine": db.engine.dialect.name}
    except Exception as e:  # pragma: no cover
        raise HTTPException(503, str(e))


# ---------------- report jobs, prefs, audit ----------------
def _job_api(r):
    return {"jobId": r.job_id, "userId": r.user_id, "houseId": r.house_id, "type": r.type, "from": r.from_date,
            "to": r.to_date, "format": r.format, "status": r.status, "progress": r.progress,
            "fileKey": r.file_key, "createdAt": r.created_at}


@app.get("/report-jobs")
def list_jobs(userId: str | None = None):
    stmt = select(db.report_jobs)
    if userId:
        stmt = stmt.where(db.report_jobs.c.user_id == userId)
    with _conn() as c:
        rows = c.execute(stmt.order_by(db.report_jobs.c.created_at.desc())).all()
    return {"items": [_job_api(r) for r in rows]}


@app.get("/report-jobs/{job_id}")
def get_job(job_id: str):
    with _conn() as c:
        r = c.execute(select(db.report_jobs).where(db.report_jobs.c.job_id == job_id)).first()
    if not r:
        not_found("job")
    return _job_api(r)


@app.post("/report-jobs", status_code=201)
async def create_job(request: Request):
    b = await request.json()
    with _conn() as c:
        n = len(c.execute(select(db.report_jobs.c.job_id)).all())
        jid = f"R-{5500 + n + 1}"
        c.execute(insert(db.report_jobs).values(job_id=jid, user_id=b["userId"], house_id=b["houseId"],
                                                type=b["type"], from_date=b["from"], to_date=b["to"],
                                                format=b["format"], status="queued", progress=0,
                                                created_at=now_iso()))
    return get_job(jid)


@app.put("/report-jobs/{job_id}")
async def update_job(job_id: str, request: Request):
    b = await request.json()
    vals = {k2: b[k] for k, k2 in (("status", "status"), ("progress", "progress"), ("fileKey", "file_key"))
            if k in b}
    with _conn() as c:
        c.execute(update(db.report_jobs).where(db.report_jobs.c.job_id == job_id).values(**vals))
    return get_job(job_id)


@app.get("/dashboard-prefs/{user_id}")
def get_prefs(user_id: str):
    with _conn() as c:
        r = c.execute(select(db.dashboard_prefs).where(db.dashboard_prefs.c.user_id == user_id)).first()
    if not r:
        return {"theme": "light", "defaultHouseId": None, "defaultPeriod": "week",
                "notify": {"push": True, "email": True, "sms": False, "sound": False}}
    return {"theme": r.theme, "defaultHouseId": r.default_house, "defaultPeriod": r.default_period,
            "notify": r.notify or {}}


@app.put("/dashboard-prefs/{user_id}")
async def put_prefs(user_id: str, request: Request):
    b = await request.json()
    vals = {"theme": b.get("theme", "light"), "default_house": b.get("defaultHouseId"),
            "default_period": b.get("defaultPeriod", "week"), "notify": b.get("notify", {})}
    with _conn() as c:
        c.execute(delete(db.dashboard_prefs).where(db.dashboard_prefs.c.user_id == user_id))
        c.execute(insert(db.dashboard_prefs).values(user_id=user_id, **vals))
    return get_prefs(user_id)


@app.post("/audit-logs", status_code=201)
async def audit(request: Request):
    b = await request.json()
    with _conn() as c:
        c.execute(insert(db.audit_logs).values(ts=now_iso(), user_id=b.get("userId"), action=b["action"],
                                               target=b.get("target"), detail=b.get("detail")))
    return {"ok": True}


@app.get("/audit-logs")
def audit_list(size: int = 50):
    with _conn() as c:
        rows = c.execute(select(db.audit_logs).order_by(db.audit_logs.c.id.desc()).limit(size)).all()
    return {"items": [{"ts": r.ts, "userId": r.user_id, "action": r.action, "target": r.target,
                       "detail": r.detail} for r in rows]}


# ---------------- P18 backups (small stand-in for the real data service) ----------------
_JOBS: list[dict] = []


@app.get("/db/backups")
def list_backups():
    return {"items": list(reversed(_JOBS))}


@app.post("/db/backups", status_code=202)
async def start_backup(request: Request):
    b = await request.json()
    if b.get("target") not in ("postgres", "mongo"):
        raise HTTPException(400, "bad target")
    job = {"job_id": f"J-{len(_JOBS) + 1:06d}", "status": "done", "target": b["target"], "started_at": now_iso(),
           "finished_at": now_iso(), "size": "1024"}
    _JOBS.append(job)
    return {"job_id": job["job_id"], "status": "queued"}


@app.post("/db/restore", status_code=202)
async def restore(request: Request):
    b = await request.json()
    job = {"job_id": f"R-{len(_JOBS) + 1:06d}", "status": "simulated", "target": b.get("target"),
           "point_in_time": b.get("point_in_time") or "latest", "note": "Demo-only restore."}
    _JOBS.append(job)
    return {"job_id": job["job_id"], "status": "accepted"}

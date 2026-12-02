"""P14 report jobs and dashboard preferences."""
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException

from ..db import pg_pool
from ..tenant import context, Ctx
from ._common import guard, iso, self_or_staff

router = APIRouter()


def _job(r) -> dict:
    return {"jobId": r["job_id"], "userId": str(r["user_id"]), "houseId": r["house_id"], "type": r["type"],
            "from": r["from_date"], "to": r["to_date"], "format": r["format"], "status": r["status"],
            "progress": r["progress"], "fileKey": r["file_key"], "createdAt": iso(r["created_at"])}


async def _get(c, job_id: str, ctx: Ctx) -> dict:
    r = await c.fetchrow("SELECT * FROM report_jobs WHERE job_id=$1", job_id)
    if not r:
        raise HTTPException(404, "job not found")
    self_or_staff(ctx, r["user_id"])
    return _job(r)


@router.get("/report-jobs")
async def list_jobs(userId: str | None = None, ctx: Ctx = Depends(context)):
    if ctx.role != "staff":
        userId = str(ctx.user_id)          # a user lists only their own jobs
    pool = await pg_pool()
    async with pool.acquire() as c:
        if userId:
            rows = await c.fetch("SELECT * FROM report_jobs WHERE user_id=$1 ORDER BY created_at DESC", int(userId))
        else:
            rows = await c.fetch("SELECT * FROM report_jobs ORDER BY created_at DESC LIMIT 500")
    return {"items": [_job(r) for r in rows]}


@router.get("/report-jobs/{job_id}")
async def get_job(job_id: str, ctx: Ctx = Depends(context)):
    pool = await pg_pool()
    async with pool.acquire() as c:
        return await _get(c, job_id, ctx)


@router.post("/report-jobs", status_code=201)
async def create_job(body: dict, ctx: Ctx = Depends(context)):
    self_or_staff(ctx, body["userId"])
    if body.get("houseId"):
        guard(ctx, body["houseId"])
    jid = "R-" + uuid.uuid4().hex[:6].upper()
    pool = await pg_pool()
    async with pool.acquire() as c:
        await c.execute(
            "INSERT INTO report_jobs(job_id,user_id,house_id,type,from_date,to_date,format,status,progress) "
            "VALUES($1,$2,$3,$4,$5,$6,$7,'queued',0)",
            jid, int(body["userId"]), body.get("houseId"), body["type"], body["from"], body["to"], body["format"])
        return await _get(c, jid, ctx)


@router.put("/report-jobs/{job_id}")
async def update_job(job_id: str, body: dict, ctx: Ctx = Depends(context)):
    pool = await pg_pool()
    async with pool.acquire() as c:
        await _get(c, job_id, ctx)
        vals = {col: body[k] for k, col in (("status", "status"), ("progress", "progress"), ("fileKey", "file_key"))
                if k in body}
        if vals:
            sets = ", ".join(f"{col}=${i + 2}" for i, col in enumerate(vals))
            await c.execute(f"UPDATE report_jobs SET {sets} WHERE job_id=$1", job_id, *vals.values())
        return await _get(c, job_id, ctx)


DEFAULT_PREFS = {"theme": "light", "defaultHouseId": None, "defaultPeriod": "week",
                 "notify": {"push": True, "email": True, "sms": False, "sound": False}}


@router.get("/dashboard-prefs/{user_id}")
async def get_prefs(user_id: int, ctx: Ctx = Depends(context)):
    self_or_staff(ctx, user_id)
    pool = await pg_pool()
    async with pool.acquire() as c:
        r = await c.fetchrow("SELECT * FROM dashboard_prefs WHERE user_id=$1", user_id)
    if not r:
        return DEFAULT_PREFS
    notify = r["notify"]
    return {"theme": r["theme"], "defaultHouseId": r["default_house"], "defaultPeriod": r["default_period"],
            "notify": json.loads(notify) if isinstance(notify, str) else (notify or {})}


@router.put("/dashboard-prefs/{user_id}")
async def put_prefs(user_id: int, body: dict, ctx: Ctx = Depends(context)):
    self_or_staff(ctx, user_id)
    pool = await pg_pool()
    async with pool.acquire() as c:
        await c.execute(
            "INSERT INTO dashboard_prefs(user_id,theme,default_house,default_period,notify) VALUES($1,$2,$3,$4,$5) "
            "ON CONFLICT (user_id) DO UPDATE SET theme=$2, default_house=$3, default_period=$4, notify=$5",
            user_id, body.get("theme", "light"), body.get("defaultHouseId"), body.get("defaultPeriod", "week"),
            json.dumps(body.get("notify", {})))
    return await get_prefs(user_id, ctx)

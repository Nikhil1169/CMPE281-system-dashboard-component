"""Data service (F4) staff screens: database health (P17) and backup / restore jobs (P18)."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.gateways.neighbors import gateways
from app.rules.access_policy import User
from app.routers.deps import require

router = APIRouter(tags=["data service (F4)"])


class BackupIn(BaseModel):
    target: str = Field(pattern="^(postgres|mongo)$")


class RestoreIn(BaseModel):
    target: str = Field(pattern="^(postgres|mongo)$")
    pointInTime: str | None = Field(None, max_length=40)


@router.get("/db/health")
async def db_health(user: User = Depends(require("backups"))):
    return await gateways().f4.db_health()


@router.get("/db/backups")
async def backups(user: User = Depends(require("backups"))):
    return {"items": await gateways().f4.backups()}


@router.post("/db/backups", status_code=202)
async def start_backup(body: BackupIn, user: User = Depends(require("backups"))):
    job = await gateways().f4.start_backup(body.target)
    await gateways().f4.audit(user.id, "db.backup", body.target, job.get("jobId"))
    return job


@router.post("/db/restore", status_code=202)
async def restore(body: RestoreIn, user: User = Depends(require("backups"))):
    job = await gateways().f4.restore(body.target, body.pointInTime)
    await gateways().f4.audit(user.id, "db.restore", body.target, body.pointInTime or "latest")
    return job

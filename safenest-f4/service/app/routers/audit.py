import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from ..db import pg_pool
from ..tenant import context, Ctx

router = APIRouter()

@router.get("/audit-logs")
async def list_audit(
    ctx: Ctx = Depends(context),
    user_id: int | None = None,
    action: str | None = None,
    page: int = 1,
    size: int = 50,
):
    if ctx.role != "staff":
        raise HTTPException(403, "staff only")
    size = min(size, 200)
    pool = await pg_pool()
    async with pool.acquire() as c:
        q = ("SELECT log_id,user_id,action,entity,house_id,details,created_at "
             "FROM audit_logs ")
        conds, args = [], []
        if user_id:
            conds.append(f"user_id=${len(args)+1}")
            args.append(user_id)
        if action:
            conds.append(f"action=${len(args)+1}")
            args.append(action)
        if conds:
            q += "WHERE " + " AND ".join(conds) + " "
        q += (f"ORDER BY created_at DESC "
              f"LIMIT ${len(args)+1} OFFSET ${len(args)+2}")
        args.extend([size, (page - 1) * size])
        rows = await c.fetch(q, *args)
    return {"items": [dict(r) for r in rows]}


class AuditIn(BaseModel):
    """P16 POST from any component (paper: every write and every refused access is audited)."""
    userId: str | None = None
    action: str
    target: str | None = None
    houseId: str | None = None
    detail: str | None = None


@router.post("/audit-logs", status_code=201)
async def add_audit(body: AuditIn, ctx: Ctx = Depends(context)):
    uid = body.userId if body.userId is not None else ctx.user_id
    try:
        uid = int(uid)
    except (TypeError, ValueError):
        uid = None                        # e.g. a failed login for an unknown e-mail
    pool = await pg_pool()
    async with pool.acquire() as c:
        log_id = await c.fetchval(
            "INSERT INTO audit_logs(user_id,action,entity,house_id,details) VALUES($1,$2,$3,$4,$5) RETURNING log_id",
            uid, body.action, body.target, body.houseId, json.dumps(body.detail))
    return {"logId": log_id}

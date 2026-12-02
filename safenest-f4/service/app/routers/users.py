"""P1 users: login lookup by e-mail (dashboard service token), one user, password change."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..db import pg_pool
from ..tenant import context, set_tenant, Ctx
from ._common import self_or_staff

router = APIRouter()


async def _house_ids(c, user_id: int, role: str) -> list[str]:
    """Owners: the active houses they own. Device team: their assigned houses. Staff: none (they see all)."""
    if role == "owner":
        rows = await c.fetch("SELECT house_id FROM houses WHERE owner_id=$1 AND status='active' ORDER BY house_id",
                             user_id)
    elif role == "device_team":
        rows = await c.fetch("SELECT a.house_id FROM house_assignments a JOIN houses h USING (house_id) "
                             "WHERE a.user_id=$1 AND h.status='active' ORDER BY a.house_id", user_id)
    else:
        rows = []
    return [r["house_id"] for r in rows]


async def _user(c, row, with_hash: bool) -> dict:
    out = {"id": str(row["user_id"]), "name": row["name"] or row["email"], "email": row["email"],
           "role": row["role"], "status": row["status"],
           "houseIds": await _house_ids(c, row["user_id"], row["role"])}
    if with_hash:
        out["pwHash"] = row["password_hash"]
    return out


@router.get("/users")
async def user_by_email(email: str, ctx: Ctx = Depends(context)):
    """P1, dashboard only: the stored hash goes to the login check, so only a staff/service token may ask."""
    if ctx.role != "staff":
        raise HTTPException(403, "staff only")
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)          # RLS: the house list is read in the caller's tenant context
            row = await c.fetchrow("SELECT * FROM users WHERE lower(email)=lower($1)", email)
            if not row:
                raise HTTPException(404, "user not found")
            return await _user(c, row, with_hash=True)


@router.get("/users/{user_id}")
async def get_user(user_id: int, ctx: Ctx = Depends(context)):
    self_or_staff(ctx, user_id)
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            row = await c.fetchrow("SELECT * FROM users WHERE user_id=$1", user_id)
            if not row:
                raise HTTPException(404, "user not found")
            return await _user(c, row, with_hash=False)


class PasswordIn(BaseModel):
    pwHash: str


@router.put("/users/{user_id}/password")
async def set_password(user_id: int, body: PasswordIn, ctx: Ctx = Depends(context)):
    self_or_staff(ctx, user_id)
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            done = await c.execute("UPDATE users SET password_hash=$2 WHERE user_id=$1", user_id, body.pwHash)
            if done.endswith(" 0"):
                raise HTTPException(404, "user not found")
            await c.execute("INSERT INTO audit_logs(user_id,action,entity) VALUES($1,'user.password',$2)",
                            int(ctx.user_id), str(user_id))
    return {"ok": True}

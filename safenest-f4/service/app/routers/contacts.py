"""P9 contacts and subscriptions of a house."""
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response

from ..db import pg_pool
from ..tenant import context, set_tenant, Ctx
from ._common import guard, iso

router = APIRouter()


async def _contacts(c, house_id: str) -> list[dict]:
    rows = await c.fetch("SELECT * FROM contacts WHERE house_id=$1 ORDER BY priority, contact_id", house_id)
    return [{"name": r["name"], "type": r["type"], "phone": r["phone"], "email": r["email"],
             "priority": r["priority"]} for r in rows]


@router.get("/houses/{house_id}/contacts")
async def get_contacts(house_id: str, ctx: Ctx = Depends(context)):
    guard(ctx, house_id)
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            return {"items": await _contacts(c, house_id)}


@router.put("/houses/{house_id}/contacts")
async def put_contacts(house_id: str, body: dict, ctx: Ctx = Depends(context)):
    """Replace the contact list (the order is the call order)."""
    guard(ctx, house_id)
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            await c.execute("DELETE FROM contacts WHERE house_id=$1", house_id)
            for i, ct in enumerate(body.get("contacts", [])):
                if not ct.get("name") or not ct.get("type"):
                    raise HTTPException(400, "every contact needs a name and a type")
                await c.execute(
                    "INSERT INTO contacts(house_id,name,type,phone,email,priority) VALUES($1,$2,$3,$4,$5,$6)",
                    house_id, ct["name"], ct["type"], ct.get("phone", ""), ct.get("email", ""),
                    ct.get("priority", i + 1))
            await c.execute("INSERT INTO audit_logs(user_id,action,entity,house_id) "
                            "VALUES($1,'contacts.save',$2,$2)", int(ctx.user_id), house_id)
            return {"items": await _contacts(c, house_id)}


def _sub(r) -> dict:
    return {"subId": r["sub_id"], "serviceType": r["service_type"], "plan": r["plan"], "status": r["status"],
            "start": iso(r["start_date"]), "end": iso(r["end_date"])}


@router.get("/houses/{house_id}/subscriptions")
async def get_subs(house_id: str, ctx: Ctx = Depends(context)):
    guard(ctx, house_id)
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            rows = await c.fetch("SELECT * FROM subscriptions WHERE house_id=$1 ORDER BY start_date, sub_id",
                                 house_id)
    return {"items": [_sub(r) for r in rows]}


@router.post("/houses/{house_id}/subscriptions", status_code=201)
async def add_sub(house_id: str, body: dict, ctx: Ctx = Depends(context)):
    """P9: 400 without an emergency contact; 409 when the same service is already active."""
    guard(ctx, house_id)
    if not body.get("serviceType"):
        raise HTTPException(400, "serviceType is required")
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            if not await c.fetchval("SELECT 1 FROM contacts WHERE house_id=$1 AND type='emergency'", house_id):
                raise HTTPException(400, "Add an emergency contact first")
            if await c.fetchval("SELECT 1 FROM subscriptions WHERE house_id=$1 AND service_type=$2 "
                                "AND status='active'", house_id, body["serviceType"]):
                raise HTTPException(409, "This service is already active")
            sid = "S-" + uuid.uuid4().hex[:6].upper()
            row = await c.fetchrow(
                "INSERT INTO subscriptions(sub_id,house_id,service_type,plan,status,start_date) "
                "VALUES($1,$2,$3,$4,'active',current_date) RETURNING *",
                sid, house_id, body["serviceType"], body.get("plan", "standard"))
            await c.execute("INSERT INTO audit_logs(user_id,action,entity,house_id) "
                            "VALUES($1,'subscription.add',$2,$3)", int(ctx.user_id), sid, house_id)
    return _sub(row)


@router.delete("/houses/{house_id}/subscriptions/{sub_id}", status_code=204)
async def cancel_sub(house_id: str, sub_id: str, ctx: Ctx = Depends(context)):
    """The service ends at the end of the billing month."""
    guard(ctx, house_id)
    today = date.today()
    end = (today.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            done = await c.execute("UPDATE subscriptions SET status='cancelled', end_date=$3 "
                                   "WHERE sub_id=$1 AND house_id=$2", sub_id, house_id, end)
            if done.endswith(" 0"):
                raise HTTPException(404, "subscription not found")
            await c.execute("INSERT INTO audit_logs(user_id,action,entity,house_id) "
                            "VALUES($1,'subscription.cancel',$2,$3)", int(ctx.user_id), sub_id, house_id)
    return Response(status_code=204)

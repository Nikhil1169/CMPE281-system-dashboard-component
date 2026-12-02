"""P23 billing of a house for a month: plan, usage, amount, invoices."""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from ..db import mdb, pg_pool
from ..tenant import context, set_tenant, Ctx
from ._common import guard

router = APIRouter()
PLAN_PRICE = {"basic": 9.0, "standard": 19.0, "premium": 39.0}


@router.get("/billing/{house_id}")
async def billing(house_id: str, month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
                  ctx: Ctx = Depends(context)):
    guard(ctx, house_id)
    month = month or date.today().strftime("%Y-%m")
    y, m = (int(v) for v in month.split("-"))
    start = datetime(y, m, 1)
    end = datetime(y + (m == 12), m % 12 + 1, 1)
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            if not await c.fetchval("SELECT 1 FROM houses WHERE house_id=$1", house_id):
                raise HTTPException(404, "not found")
            subs = await c.fetch("SELECT * FROM subscriptions WHERE house_id=$1 AND status='active'", house_id)
    events = await run_in_threadpool(mdb["sensor_events"].count_documents,
                                     {"house_id": house_id, "ts": {"$gte": start, "$lt": end}})
    amount = round(sum(PLAN_PRICE.get(s["plan"], 19.0) for s in subs), 2)
    invoices = []
    for k in range(1, 4):
        mm, yy = m - k, y
        while mm <= 0:
            mm, yy = mm + 12, yy - 1
        invoices.append({"invoiceId": f"INV-{house_id[2:]}-{yy}{mm:02d}", "month": f"{yy}-{mm:02d}",
                         "amount": amount, "status": "paid"})
    return {"plan": ", ".join(f"{s['service_type']} ({s['plan']})" for s in subs) or "none", "month": month,
            "usage": {"clips": events, "alerts": events, "storageMb": round(events * 1.8, 1)},
            "amount": amount, "invoices": invoices}

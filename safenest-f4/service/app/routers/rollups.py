"""P12 statistics rollups (F4.5), stored in MongoDB stats_rollups as the paper says (3.8.3, Fig. 23).

Documents are stored and returned as given (camelCase fields, _id = houseId:start), so their keys are never renamed.
"""
from fastapi import APIRouter, Depends, Query
from fastapi.concurrency import run_in_threadpool
from pymongo import ReplaceOne

from ..db import mdb
from ..tenant import context, Ctx
from ._common import guard

router = APIRouter()


@router.get("/rollups")
async def get_rollups(step: str = "hour", houseId: str | None = None,
                      frm: str | None = Query(None, alias="from"), to: str | None = None,
                      ctx: Ctx = Depends(context)):
    q: dict = {"step": step}
    if houseId:
        guard(ctx, houseId)
        q["houseId"] = houseId
    elif ctx.role != "staff":
        q["houseId"] = {"$in": ctx.house_ids}
    if frm or to:
        q["start"] = {**({"$gte": frm} if frm else {}), **({"$lt": to} if to else {})}

    def _find():
        return list(mdb["stats_rollups"].find(q).sort("start", 1))
    return {"items": await run_in_threadpool(_find)}


@router.post("/rollups", status_code=201)
async def save_rollups(body: dict, ctx: Ctx = Depends(context)):
    docs = body.get("items", [])
    for d in docs:
        guard(ctx, d["houseId"])
    if docs:
        await run_in_threadpool(mdb["stats_rollups"].bulk_write,
                                [ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs])
    return {"saved": len(docs)}

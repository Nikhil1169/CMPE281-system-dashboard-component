"""P4 rooms and layout of a house (floor, box as fractions of the plan, monitoring profile)."""
import json

from fastapi import APIRouter, Depends

from ..db import pg_pool
from ..tenant import context, set_tenant, Ctx
from ._common import guard

router = APIRouter()

COLS = {"name": "name", "type": "type", "floor": "floor", "x": "x", "y": "y", "w": "w", "h": "h",
        "audioOn": "audio_on", "cameraOn": "camera_on", "sensitivity": "sensitivity", "schedule": "schedule",
        "version": "version", "applyState": "apply_state"}


def _room(r) -> dict:
    sched = r["schedule"]
    return {"roomId": r["room_id"], "houseId": r["house_id"], "name": r["name"], "type": r["type"],
            "floor": r["floor"], "x": r["x"], "y": r["y"], "w": r["w"], "h": r["h"], "audioOn": r["audio_on"],
            "cameraOn": r["camera_on"], "sensitivity": r["sensitivity"],
            "schedule": json.loads(sched) if isinstance(sched, str) else (sched or []),
            "version": r["version"], "applyState": r["apply_state"]}


async def _rooms(c, house_id: str, floor: int | None = None) -> list[dict]:
    if floor is None:
        rows = await c.fetch("SELECT * FROM rooms WHERE house_id=$1 ORDER BY room_id", house_id)
    else:
        rows = await c.fetch("SELECT * FROM rooms WHERE house_id=$1 AND floor=$2 ORDER BY room_id", house_id, floor)
    return [_room(r) for r in rows]


@router.get("/houses/{house_id}/rooms")
async def get_rooms(house_id: str, floor: int | None = None, ctx: Ctx = Depends(context)):
    guard(ctx, house_id)
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            return {"items": await _rooms(c, house_id, floor)}


@router.put("/houses/{house_id}/rooms")
async def put_rooms(house_id: str, body: dict, ctx: Ctx = Depends(context)):
    """Save several rooms: layout (floor, x, y, w, h) and/or profile fields. Unknown roomIds are created."""
    guard(ctx, house_id)
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            for rm in body.get("rooms", []):
                vals = {col: (json.dumps(rm[k]) if k == "schedule" else rm[k]) for k, col in COLS.items() if k in rm}
                exists = await c.fetchval("SELECT 1 FROM rooms WHERE room_id=$1 AND house_id=$2",
                                          rm["roomId"], house_id)
                if exists and vals:
                    sets = ", ".join(f"{col}=${i + 3}" for i, col in enumerate(vals))
                    await c.execute(f"UPDATE rooms SET {sets} WHERE room_id=$1 AND house_id=$2",
                                    rm["roomId"], house_id, *vals.values())
                elif not exists:
                    cols = ["room_id", "house_id", *vals]
                    marks = ", ".join(f"${i + 1}" for i in range(len(cols)))
                    await c.execute(f"INSERT INTO rooms({', '.join(cols)}) VALUES({marks})",
                                    rm["roomId"], house_id, *vals.values())
            await c.execute("INSERT INTO audit_logs(user_id,action,entity,house_id) VALUES($1,'rooms.save',$2,$2)",
                            int(ctx.user_id), house_id)
            return {"items": await _rooms(c, house_id)}

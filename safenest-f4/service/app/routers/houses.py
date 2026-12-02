import json
import uuid
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel
from ..db import pg_pool, r
from ..tenant import context, set_tenant, Ctx

IDEMPOTENCY_TTL_SECONDS = 24 * 3600

router = APIRouter()

# Columns of a house record (P2/P3). owner_email comes from the owner's user row.
HOUSE_COLS = (
    "h.house_id, h.name, h.owner_id, u.email AS owner_email, h.address_line, h.city, h.state, h.zip, "
    "h.lat, h.lng, h.timezone, h.residents, h.status, h.close_reason, h.version, h.created_at"
)
HOUSE_FROM = "FROM houses h LEFT JOIN users u ON u.user_id = h.owner_id"


def _house(row) -> dict:
    d = dict(row)
    if isinstance(d.get("residents"), str):
        d["residents"] = json.loads(d["residents"])
    if d.get("created_at") is not None:
        d["created_at"] = d["created_at"].isoformat()
    return d


class HouseIn(BaseModel):
    # Accepts snake_case (this service) and camelCase (the paper's JSON contract, used by the dashboard).
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
    name: str
    address_line: str
    city: str
    state: str
    zip: str
    lat: float | None = None
    lng: float | None = None
    timezone: str = "America/Los_Angeles"
    owner_email: str | None = None
    residents: list[dict] = []
    contacts: list[dict] = []


class HouseUpdate(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
    version: int
    name: str | None = None
    address_line: str | None = None
    city: str | None = None
    state: str | None = None
    zip: str | None = None
    lat: float | None = None
    lng: float | None = None
    timezone: str | None = None
    owner_email: str | None = None
    residents: list[dict] | None = None


@router.get("/houses")
async def list_houses(
    ctx: Ctx = Depends(context), page: int = 1, size: int = 50,
    ids: str | None = None, bbox: str | None = None, q: str | None = None,
    status: str | None = None,
    include_closed: bool = Query(False, alias="includeClosed"),
):
    """P2: page of houses. Filters: ids (comma list), bbox (minLng,minLat,maxLng,maxLat), q (name or address),
    status; closed houses only with includeClosed. The answer has the total, so callers can page."""
    size = min(size, 500)
    conds, args = [], []

    def arg(v):
        args.append(v)
        return f"${len(args)}"

    # Explicit tenant filter in addition to Postgres RLS. RLS is
    # the backstop; this keeps the guarantee visible in the code
    # and independent of how the DB role is configured.
    if ctx.role != "staff":
        conds.append(f"h.house_id = ANY({arg(ctx.house_ids)}::text[])")
    if ids is not None:
        conds.append(f"h.house_id = ANY({arg([i for i in ids.split(',') if i])}::text[])")
    if status:
        conds.append(f"h.status = {arg(status)}")
    elif not include_closed:
        conds.append("h.status = 'active'")
    if bbox:
        try:
            mnx, mny, mxx, mxy = (float(v) for v in bbox.split(","))
        except ValueError:
            raise HTTPException(400, "bbox is minLng,minLat,maxLng,maxLat")
        conds.append(f"h.lng BETWEEN {arg(mnx)} AND {arg(mxx)} AND h.lat BETWEEN {arg(mny)} AND {arg(mxy)}")
    if q:
        like = arg(f"%{q}%")
        conds.append(f"(h.name ILIKE {like} OR h.address_line ILIKE {like} OR h.city ILIKE {like})")
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            total = await c.fetchval(f"SELECT count(*) {HOUSE_FROM} {where}", *args)
            rows = await c.fetch(
                f"SELECT {HOUSE_COLS} {HOUSE_FROM} {where} ORDER BY h.house_id "
                f"LIMIT {arg(size)} OFFSET {arg((page - 1) * size)}", *args)
    return {"items": [_house(r) for r in rows], "page": page, "size": size, "total": total}

@router.get("/houses/{house_id}")
async def get_house(house_id: str, ctx: Ctx = Depends(context)):
    if not ctx.allows(house_id):
        raise HTTPException(403, "forbidden")
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            row = await c.fetchrow(f"SELECT {HOUSE_COLS} {HOUSE_FROM} WHERE h.house_id=$1", house_id)
    if not row:
        raise HTTPException(404, "not found")
    return _house(row)

@router.post("/houses", status_code=201)
async def create_house(
    body: HouseIn,
    ctx: Ctx = Depends(context),
    idempotency_key: str | None = Header(None),
):
    if ctx.role not in ("staff", "owner"):
        raise HTTPException(403, "forbidden")

    # Idempotency-Key: a retried create returns the first result instead of
    # making a second house. Keyed per caller so keys cannot collide across
    # tenants. SET NX is the claim; the stored value is the response.
    rkey = None
    if idempotency_key:
        rkey = f"idem:house:{ctx.user_id}:{idempotency_key}"
        claimed = await r.set(rkey, "", nx=True, ex=IDEMPOTENCY_TTL_SECONDS)
        if not claimed:
            prior = await r.get(rkey)
            if prior:
                return json.loads(prior)
            raise HTTPException(409, "request with this Idempotency-Key is in flight")

    hid = f"H-{uuid.uuid4().hex[:6].upper()}"
    try:
        pool = await pg_pool()
        async with pool.acquire() as c:
            async with c.transaction():
                await set_tenant(c, ctx)
                # P2: 409 when an active home already has this address
                dup = await c.fetchval(
                    "SELECT house_id FROM houses WHERE lower(address_line)=lower($1) AND zip=$2 "
                    "AND status='active'", body.address_line, body.zip)
                if dup:
                    raise HTTPException(409, "A home at this address already exists")
                if ctx.role == "owner":
                    owner_id = int(ctx.user_id)
                elif body.owner_email:
                    owner_id = await c.fetchval("SELECT user_id FROM users WHERE lower(email)=lower($1)",
                                                body.owner_email)
                else:
                    owner_id = None
                await c.execute(
                    "INSERT INTO houses(house_id,name,address_line,city,"
                    "state,zip,lat,lng,timezone,owner_id,residents) "
                    "VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)",
                    hid, body.name, body.address_line, body.city,
                    body.state, body.zip, body.lat, body.lng,
                    body.timezone, owner_id, json.dumps(body.residents),
                )
                # The creator may now write this house's rows in the same transaction (RLS context).
                await c.execute("SELECT set_config('app.house_ids', $1, true)",
                                ",".join([*ctx.house_ids, hid]))
                for i, ct in enumerate(body.contacts):
                    await c.execute(
                        "INSERT INTO contacts(house_id,name,type,phone,email,priority) VALUES($1,$2,$3,$4,$5,$6)",
                        hid, ct["name"], ct.get("type", "family"), ct.get("phone", ""), ct.get("email", ""),
                        ct.get("priority", i + 1))
                await c.execute(
                    "INSERT INTO audit_logs(user_id,action,entity,house_id,details) "
                    "VALUES($1,$2,$3,$4,$5)",
                    int(ctx.user_id), "house.create", hid, hid,
                    json.dumps(body.model_dump()),
                )
                row = await c.fetchrow(f"SELECT {HOUSE_COLS} {HOUSE_FROM} WHERE h.house_id=$1", hid)
    except Exception:
        # Release the claim so a retry is not locked out by a failed attempt.
        if rkey:
            await r.delete(rkey)
        raise
    created = _house(row)
    if rkey:
        await r.set(rkey, json.dumps(created), ex=IDEMPOTENCY_TTL_SECONDS)
    return created

@router.put("/houses/{house_id}")
async def update_house(house_id: str, body: HouseUpdate, ctx: Ctx = Depends(context)):
    """P3 PUT: replace fields; the version must match (409 otherwise)."""
    if not ctx.allows(house_id):
        raise HTTPException(403, "forbidden")
    fields = body.model_dump(exclude_unset=True, exclude={"version", "owner_email"})
    if "residents" in fields:
        fields["residents"] = json.dumps(fields["residents"])
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            cur = await c.fetchrow("SELECT version FROM houses WHERE house_id=$1 FOR UPDATE", house_id)
            if not cur:
                raise HTTPException(404, "not found")
            if cur["version"] != body.version:
                raise HTTPException(409, "The record was changed by someone else")
            if body.owner_email is not None and ctx.role == "staff":
                fields["owner_id"] = await c.fetchval(
                    "SELECT user_id FROM users WHERE lower(email)=lower($1)", body.owner_email)
            sets = [f"{k}=${i + 2}" for i, k in enumerate(fields)] + ["version=version+1"]
            await c.execute(f"UPDATE houses SET {', '.join(sets)} WHERE house_id=$1", house_id, *fields.values())
            await c.execute(
                "INSERT INTO audit_logs(user_id,action,entity,house_id,details) VALUES($1,$2,$3,$4,$5)",
                int(ctx.user_id), "house.update", house_id, house_id, json.dumps(sorted(fields)))
            row = await c.fetchrow(f"SELECT {HOUSE_COLS} {HOUSE_FROM} WHERE h.house_id=$1", house_id)
    return _house(row)

@router.delete("/houses/{house_id}", status_code=204)
async def close_house(house_id: str, reason: str, ctx: Ctx = Depends(context)):
    """P3 DELETE: closing is a status change; the data stay until retention ends (Table 54)."""
    if not ctx.allows(house_id) or ctx.role not in ("staff", "owner"):
        raise HTTPException(403, "forbidden")
    pool = await pg_pool()
    async with pool.acquire() as c:
        async with c.transaction():
            await set_tenant(c, ctx)
            done = await c.execute(
                "UPDATE houses SET status='closed', close_reason=$2, version=version+1 "
                "WHERE house_id=$1 AND status='active'", house_id, reason)
            if done.endswith(" 0"):
                raise HTTPException(404, "not found")
            await c.execute(
                "INSERT INTO audit_logs(user_id,action,entity,house_id,details) VALUES($1,$2,$3,$4,$5)",
                int(ctx.user_id), "house.close", house_id, house_id, json.dumps({"reason": reason}))
    return Response(status_code=204)

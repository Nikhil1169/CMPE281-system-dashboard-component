"""A9 health check for the load balancer, and the staff System health page (F1.16)."""
import json

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.config import settings
from app.gateways.neighbors import gateways
from app.infra.kv import get_redis, redis_up
from app.live.live_hub import hub
from app.rules.access_policy import User
from app.routers.deps import require

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    """200 with deps; 503 when Redis is down so the load balancer moves users to another instance."""
    r_up = await redis_up()
    deps = {"redis": "up" if r_up else "down", **(await gateways().health())}
    body = {"status": "up" if r_up else "down", "version": settings.version, "deps": deps}
    return JSONResponse(body, status_code=200 if r_up else 503)


@router.get("/system/health")
async def system_health(user: User = Depends(require("admin_stats"))):
    gw = gateways()
    deps = {"redis": "up" if await redis_up() else "down", **(await gw.health())}
    breakers = {n: g.breaker.state for n, g in (("f2", gw.f2), ("f3", gw.f3), ("f4", gw.f4))}
    try:
        db = await gw.f4.db_health()
    except Exception:
        db = None
    try:
        audit = await gw.f4.audit_list()
    except Exception:
        audit = []
    return {"version": settings.version, "deps": deps, "breakers": breakers, "database": db,
            "liveConnections": len(hub.conns), "redisMode": "redis" if settings.redis_url else "in-memory",
            "neighbors": {"f2": settings.f2_url, "f3": settings.f3_url, "f4": settings.f4_url},
            "audit": audit}


@router.get("/dev/outbox")
async def outbox():
    """Development helper: the e-mails the notification service would send (password reset links)."""
    return {"items": [json.loads(x) for x in await get_redis().lrange("dev:outbox", 0, 19)]}

"""SafeNest System Dashboard service (F1). FastAPI + Uvicorn (paper Table 3).

Base path /api/v1 (Table 6). WebSocket /ws/v1/live.
When the neighbors are "local", the stubs are also mounted at /stubs so the simulator can reach them.
"""
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.errors import ApiError, api_error_handler, error_body, validation_handler
from app.infra.kv import get_redis
from app.jobs.job_worker import job_worker
from app.jobs.rollup_task import last_rollup_end, rollup_task
from app.live.live_hub import bridge, stats_ticker
from app.routers import (alert_link, alert_monitor, auth, data_admin, geo, health, houses, live, reports,
                         settings as settings_router, stats)
from app.rules.access_policy import User

log = logging.getLogger("safenest")
_bg: list[asyncio.Task] = []


async def _catch_up_rollups():
    """Rollup state lives in Redis; after a restart, rebuild the last 31 days once."""
    try:
        if await last_rollup_end("day") is None:
            n = await rollup_task.backfill(datetime.now(timezone.utc) - timedelta(days=31))
            log.info("rollup backfill wrote %s documents", n)
    except Exception as e:  # neighbors may still be starting
        log.warning("rollup backfill skipped: %s", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.f4_url == "local" and os.environ.get("AUTO_SEED", "1") == "1":
        from stubs.seed import seed_if_empty
        await asyncio.to_thread(seed_if_empty)
    await bridge.start()
    staff = lambda: User(id="system", name="system", email="", role="staff")  # noqa: E731
    _bg.extend([asyncio.create_task(job_worker.run()), asyncio.create_task(rollup_task.run_forever()),
                asyncio.create_task(stats_ticker(staff)), asyncio.create_task(_catch_up_rollups())])
    yield
    for t in _bg:
        t.cancel()
    if bridge.task:
        bridge.task.cancel()


app = FastAPI(title="SafeNest System Dashboard (F1)", version=settings.version, lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","), allow_methods=["*"],
                   allow_headers=["*"], expose_headers=["Retry-After"])
app.add_exception_handler(ApiError, api_error_handler)
app.add_exception_handler(RequestValidationError, validation_handler)


@app.exception_handler(StarletteHTTPException)
async def http_handler(_, exc: StarletteHTTPException):
    from fastapi.responses import JSONResponse
    return JSONResponse(error_body(exc.status_code, str(exc.detail)), status_code=exc.status_code)


for r in (auth.router, auth.prefs_router, houses.router, stats.router, reports.router, settings_router.router,
          health.router, alert_link.router, alert_monitor.router, data_admin.router, geo.router):
    app.include_router(r, prefix="/api/v1")
app.include_router(live.router)

if settings.f4_url == "local":
    from stubs.main import app as stubs_app
    app.mount("/stubs", stubs_app)


@app.get("/")
async def root():
    return {"service": "SafeNest dashboard (F1)", "api": "/api/v1", "live": "/ws/v1/live", "docs": "/docs",
            "redis": "redis" if settings.redis_url else "in-memory"}


def _touch():  # keep get_redis imported for side-effect-free startup checks
    return get_redis

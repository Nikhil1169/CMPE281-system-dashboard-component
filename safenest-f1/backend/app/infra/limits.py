"""Rate limits and idempotency (paper Table 6).

rl:{user}:{min}  100 requests per minute per user; login: 10 tries per minute per address.
idem:{user}:{key} the first answer of a POST with an Idempotency-Key, returned for repeats (24 h).
"""
import json
import time

from app.config import settings
from app.errors import ApiError
from app.infra.kv import get_redis


async def check_rate(bucket: str, limit: int):
    minute = int(time.time() // 60)
    key = f"rl:{bucket}:{minute}"
    r = get_redis()
    n = await r.incr(key)
    if n == 1:
        await r.expire(key, 60)
    if n > limit:
        retry = 60 - int(time.time()) % 60
        raise ApiError(429, "Too many requests. Try again shortly.", headers={"Retry-After": str(retry)})


async def user_rate(user_id: str):
    await check_rate(user_id, settings.rate_limit_per_min)


async def login_rate(address: str):
    await check_rate("login:" + address, settings.login_tries_per_min)


async def idem_get(user_id: str, key: str | None):
    if not key:
        return None
    v = await get_redis().get(f"idem:{user_id}:{key}")
    return json.loads(v) if v else None


async def idem_put(user_id: str, key: str | None, value):
    if key:
        await get_redis().set(f"idem:{user_id}:{key}", json.dumps(value), ex=24 * 3600)

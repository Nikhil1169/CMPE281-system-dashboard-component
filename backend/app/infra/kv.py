"""Redis connection (paper Table 3: cache, sessions, pub/sub, rate limits).

If REDIS_URL is empty, an in-memory fakeredis server is used. It supports the same commands and
pub/sub, but only inside one process, so dev-lite mode runs the stubs in the same process.
"""
import redis.asyncio as aioredis
from fakeredis import FakeServer
from fakeredis import aioredis as fake_aioredis

from app.config import settings

_client = None
_fake_server = FakeServer()


def get_redis():
    global _client
    if _client is None:
        if settings.redis_url:
            _client = aioredis.from_url(settings.redis_url, decode_responses=True)
        else:
            _client = fake_aioredis.FakeRedis(server=_fake_server, decode_responses=True)
    return _client


def reset_redis():
    """Used by tests: start with an empty in-memory store."""
    global _client, _fake_server
    _fake_server = FakeServer()
    _client = None


async def redis_up() -> bool:
    try:
        return bool(await get_redis().ping())
    except Exception:
        return False

"""Cache (Fig. 6) over Redis keys of Table 20: cache:own:{h} 30 s, cache:adm:{r} 30 s, cache:map:{box} 10 s."""
import json

from app.infra.kv import get_redis


class Cache:
    async def get(self, key: str):
        v = await get_redis().get(key)
        return json.loads(v) if v else None

    async def set(self, key: str, value, ttl: int):
        await get_redis().set(key, json.dumps(value), ex=ttl)

    async def drop(self, prefix: str):
        r = get_redis()
        keys = [k async for k in r.scan_iter(match=prefix + "*")]
        if keys:
            await r.delete(*keys)


cache = Cache()

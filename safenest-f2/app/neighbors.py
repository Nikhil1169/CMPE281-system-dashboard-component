"""Calls to other components (paper Table 30): the data service F4 for every record, the alert monitor F3 for
device.missed, Redis for state and live events. Every HTTP call: 2 s timeout, one retry for reads, a circuit breaker.
"""
import json
import time

import httpx
import jwt

from app.config import settings


def service_token(audience: str) -> str:
    """Short-lived token for a neighbor. F4 knows staff scope as user 0 for background work (Table 53);
    F3 knows the service role (Table 38 "sv")."""
    now = int(time.time())
    claims = {"iss": "f2", "aud": audience, "iat": now, "exp": now + 120, "name": "SafeNest device manager"}
    if audience == "f4":
        claims.update(sub="0", role="staff", houses=[])
    else:
        claims.update(sub="f2-service", role="service", houses=[])
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


class NeighborDown(Exception):
    pass


class NeighborError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


class Breaker:
    """Open after 5 failures in a row; let one call through after 15 s."""

    def __init__(self, limit: int = 5, cool: float = 15):
        self.limit, self.cool, self.fails, self.opened = limit, cool, 0, 0.0

    def allow(self) -> bool:
        return self.fails < self.limit or time.monotonic() - self.opened > self.cool

    def ok(self):
        self.fails = 0

    def fail(self):
        self.fails += 1
        if self.fails >= self.limit:
            self.opened = time.monotonic()


class Neighbor:
    def __init__(self, name: str, base: str, audience: str, timeout: float = 2.0):
        self.name, self.audience = name, audience
        self.http = httpx.AsyncClient(base_url=base, timeout=timeout)
        self.breaker = Breaker()

    async def call(self, method: str, path: str, **kw):
        if not self.breaker.allow():
            raise NeighborDown(f"{self.name}: circuit open")
        kw["headers"] = {"authorization": f"Bearer {service_token(self.audience)}", **(kw.get("headers") or {})}
        last: Exception | None = None
        for _ in range(2 if method == "GET" else 1):
            try:
                r = await self.http.request(method, path, **kw)
            except (httpx.TransportError, httpx.TimeoutException) as e:
                last = e
                continue
            if r.status_code >= 500:
                last = NeighborDown(f"{self.name} answered {r.status_code}")
                continue
            self.breaker.ok()
            if r.status_code >= 400:
                try:
                    detail = r.json().get("detail", r.text)
                except ValueError:
                    detail = r.text
                raise NeighborError(r.status_code, str(detail))
            return None if r.status_code == 204 else r.json()
        self.breaker.fail()
        raise NeighborDown(f"{self.name}: {last}")


class F4(Neighbor):
    """Device records, configuration versions, command log and telemetry live in the data service."""

    def __init__(self):
        super().__init__("data service (F4)", settings.f4_url, "f4", timeout=5.0)

    async def devices(self, house_ids: list[str] | None = None, include_closed: bool = False) -> list[dict]:
        params = {"includeClosed": str(include_closed).lower()}
        if house_ids:
            params["houseIds"] = ",".join(house_ids)
        return (await self.call("GET", "/devices", params=params))["items"]

    async def device(self, device_id: str) -> dict:
        return await self.call("GET", f"/devices/{device_id}")

    async def create(self, body: dict) -> dict:
        return await self.call("POST", "/devices", json=body)

    async def patch(self, device_id: str, body: dict) -> dict:
        return await self.call("PATCH", f"/devices/{device_id}", json=body)

    async def patch_states(self, items: list[dict]) -> dict:
        return await self.call("PATCH", "/devices-state", json={"items": items})

    async def configs(self, device_id: str) -> list[dict]:
        return (await self.call("GET", f"/devices/{device_id}/configs"))["items"]

    async def add_config(self, device_id: str, config: dict, actor: str | None) -> dict:
        return await self.call("POST", f"/devices/{device_id}/configs", json={"config": config, "actor": actor})

    async def config_state(self, device_id: str, version: int, state: str) -> dict:
        return await self.call("PATCH", f"/devices/{device_id}/configs/{version}", json={"state": state})

    async def add_command(self, body: dict) -> dict:
        return await self.call("POST", "/command-log", json=body)

    async def command(self, command_id: str) -> dict:
        return await self.call("GET", f"/command-log/{command_id}")

    async def finish_command(self, command_id: str, status: str, result: dict | None) -> dict:
        return await self.call("PATCH", f"/command-log/{command_id}", json={"status": status, "result": result})

    async def telemetry(self, items: list[dict]) -> dict:
        return await self.call("POST", "/telemetry", json={"items": items})

    async def telemetry_of(self, device_id: str, hours: int) -> list[dict]:
        return (await self.call("GET", f"/devices/{device_id}/telemetry", params={"hours": hours}))["items"]


class F3(Neighbor):
    def __init__(self):
        super().__init__("alert monitor (F3)", settings.f3_url, "f3")

    async def device_missed(self, device_id: str, last_seen: str | None = None, offline_since: str | None = None,
                            event_id: str | None = None) -> dict:
        """device.missed (F3's schema: eventId, lastSeen, offlineSince). With offlineSince F3 applies its own
        10-minute rule; it raises the warning once the device has been offline that long."""
        return await self.call("POST", f"/devices/{device_id}/missed",
                               json={"eventId": event_id, "lastSeen": last_seen, "offlineSince": offline_since})


class Events:
    """Redis: dev:state:{id} cache, device.state on evt:house:{houseId} (the dashboard's live channel, Table 11),
    device.missed on evt:device:missed."""

    def __init__(self, url: str | None = None):
        import redis.asyncio as redis
        self.r = redis.from_url(url or settings.redis_url, decode_responses=True)

    async def cache(self, d: dict):
        await self.r.hset(f"dev:state:{d['deviceId']}", mapping={k: json.dumps(v) for k, v in d.items()})

    async def publish(self, channel: str, type_: str, data: dict):
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        await self.r.publish(channel, json.dumps({"type": type_, "ts": ts, "data": data}))

    async def ping(self) -> bool:
        return bool(await self.r.ping())

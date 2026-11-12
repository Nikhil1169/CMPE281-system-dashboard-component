"""Live channel (paper 2.4.1, Table 10, Fig. 4, Algorithm 4, Fig. 15 and 19).

LiveHub: gives each event the next seq of its topic, stores it for resume (recent:{topic}, last 200,
120 s) and sends it to every connection that may see the topic.
Connection: one browser socket; the user, its topics and the last ping.
EventBridge: listens to Redis evt:house:*, evt:user:*, evt:system; drops cache entries of the
house, recomputes the house color (publishing house.status when it changes) and forwards events.
"""
import asyncio
import json
import time
from datetime import datetime, timezone

from fastapi import WebSocket

from app.infra.cache import cache
from app.infra.kv import get_redis
from app.rules.access_policy import AccessPolicy, User

MAX_TOPICS = 20
MAX_CONNS_PER_USER = 5
REPLAY_SIZE = 200
REPLAY_TTL = 120
SLOW_QUEUE = 50


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Connection:
    def __init__(self, ws: WebSocket, user: User):
        self.ws, self.user = ws, user
        self.topics: set[str] = set()
        self.last_ping = time.monotonic()
        self.out: asyncio.Queue = asyncio.Queue()
        self.writer: asyncio.Task | None = None

    @property
    def slow(self) -> bool:
        return self.out.qsize() > SLOW_QUEUE

    def allowed(self, topic: str) -> bool:
        """Only events of houses the user may see (2.4.1); system for staff only."""
        if topic.startswith("house:"):
            return AccessPolicy.can_read(self.user, topic.split(":", 1)[1])
        if topic == "houses:mine":
            return True
        if topic == "system":
            return self.user.role == "staff"
        if topic == f"user:{self.user.id}" or topic == "reports:me":
            return True
        return False

    def wants(self, topic: str) -> bool:
        if topic in self.topics:
            return True
        if topic.startswith("house:") and "houses:mine" in self.topics:
            return True
        if topic == f"user:{self.user.id}" and "reports:me" in self.topics:
            return True
        return False

    async def send(self, msg: dict):
        await self.out.put(msg)

    async def _write_loop(self):
        while True:
            msg = await self.out.get()
            await self.ws.send_text(json.dumps(msg))

    async def close(self, code: int = 1000):
        if self.writer:
            self.writer.cancel()
        try:
            await self.ws.close(code)
        except Exception:
            pass


class LiveHub:
    def __init__(self):
        self.conns: set[Connection] = set()

    def count_for(self, user_id: str) -> int:
        return len([c for c in self.conns if c.user.id == user_id])

    async def accept(self, conn: Connection):
        self.conns.add(conn)
        conn.writer = asyncio.create_task(conn._write_loop())

    def remove(self, conn: Connection):
        self.conns.discard(conn)
        if conn.writer:
            conn.writer.cancel()

    async def subscribe(self, conn: Connection, topics: list[str]) -> list[str]:
        ok = []
        for t in topics:
            if t == "reports:me":
                t_real = "reports:me"
            else:
                t_real = t
            if len(conn.topics) >= MAX_TOPICS:
                break
            if conn.allowed(t_real):
                conn.topics.add(t_real)
                ok.append(t_real)
        return ok

    async def publish(self, topic: str, ev_type: str, data: dict):
        """Algorithm 4."""
        r = get_redis()
        seq = await r.incr("seq:" + topic)
        msg = {"seq": seq, "ts": now_iso(), "topic": topic, "type": ev_type, "data": data}
        raw = json.dumps(msg)
        await r.lpush("recent:" + topic, raw)
        await r.ltrim("recent:" + topic, 0, REPLAY_SIZE - 1)
        await r.expire("recent:" + topic, REPLAY_TTL)
        for c in list(self.conns):
            if c.wants(topic) and c.allowed(topic):
                if c.slow and ev_type == "stats.tick":
                    continue        # drop stats.tick first, never alerts
                await c.send(msg)
        return msg

    async def resume(self, conn: Connection, last_seq: dict[str, int]):
        """Send the events the browser missed (last 200 per topic, 2 minutes)."""
        r = get_redis()
        sent = 0
        for topic, seq in last_seq.items():
            if not conn.allowed(topic):
                continue
            raw = await r.lrange("recent:" + topic, 0, REPLAY_SIZE - 1)
            for m in reversed([json.loads(x) for x in raw]):
                if m["seq"] > int(seq):
                    await conn.send(m)
                    sent += 1
        return sent


hub = LiveHub()


class EventBridge:
    def __init__(self, hub: LiveHub):
        self.hub = hub
        self.task: asyncio.Task | None = None

    async def start(self):
        pubsub = get_redis().pubsub()
        await pubsub.psubscribe("evt:house:*", "evt:user:*", "evt:system")
        self.task = asyncio.create_task(self._loop(pubsub))

    async def _loop(self, pubsub):
        while True:
            try:
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg and msg.get("type") in ("pmessage", "message"):
                    await self.on_message(msg["channel"], msg["data"])
            except asyncio.CancelledError:
                raise
            except Exception:
                await asyncio.sleep(0.2)

    async def invalidate(self, house_id: str):
        """A live event removes the cache entries of the house, so a cached page is never older than the last event."""
        await cache.drop(f"cache:own:{house_id}")
        await cache.drop("cache:map:")
        await cache.drop("cache:adm:")

    async def on_message(self, channel: str, raw: str):
        ev = json.loads(raw)
        if channel.startswith("evt:user:"):
            await self.hub.publish("user:" + channel.split(":", 2)[2], ev["type"], ev["data"])
            return
        if channel == "evt:system":
            await self.hub.publish("system", ev["type"], ev["data"])
            return
        house_id = channel.split(":", 2)[2]
        topic = f"house:{house_id}"
        if ev["type"] == "house.status":
            await self.hub.publish(topic, ev["type"], ev["data"])
            return
        await self.invalidate(house_id)
        await self.hub.publish(topic, ev["type"], ev["data"])          # forward first: < 1 s target
        if ev["type"] == "device.state" and ev["data"].get("applyState") == "applied" and ev["data"].get("roomId"):
            await self._room_applied(house_id, ev["data"]["roomId"])
        await self.recolor(house_id)

    async def _room_applied(self, house_id: str, room_id: str):
        from app.gateways.neighbors import gateways
        try:
            await gateways().f4.save_rooms(house_id, [{"roomId": room_id, "applyState": "applied"}])
        except Exception:
            pass

    async def recolor(self, house_id: str):
        """Recompute the color; publish house.status (old, new, reason) on evt:house:{id} if it changed."""
        from app.services.map_service import map_service
        r = get_redis()
        try:
            color, reason, _, _ = await map_service.status_of(house_id)
        except Exception:
            return
        old = await r.get(f"color:{house_id}")
        if old != color:
            await r.set(f"color:{house_id}", color)
            await r.publish(f"evt:house:{house_id}", json.dumps(
                {"type": "house.status", "data": {"houseId": house_id, "old": old, "new": color, "reason": reason}}))


bridge = EventBridge(hub)


async def stats_ticker(user_factory):
    """Every 10 s, staff connections on the system topic get counts for the operations view."""
    from app.config import settings
    from app.services.stats_service import stats_service
    while True:
        await asyncio.sleep(settings.stats_tick_seconds)
        try:
            if any("system" in c.topics for c in hub.conns):
                s = await stats_service.admin("24h", user_factory())
                await hub.publish("system", "stats.tick", {"houses": s["houses"], "devices": s["devices"],
                                                           "openAlerts": s["openAlerts"], "ai": {"latencyMs": s["ai"]["latencyMs"]},
                                                           "servers": s["servers"]})
        except Exception:
            pass

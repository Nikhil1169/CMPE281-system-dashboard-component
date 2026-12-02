import asyncio
import json
import logging
from typing import Any

from fastapi import WebSocket

from app.config import settings

log = logging.getLogger("safenest.ws")


class RedisPublisher:
    """Publishes alert events on the platform channel evt:house:{houseId} (Table 39), so the dashboard (F1)
    sees them live. Disabled when REDIS_URL is empty; a publish failure never breaks the alert flow."""

    def __init__(self):
        self._client = None

    def _redis(self):
        if self._client is None and settings.redis_url:
            import redis.asyncio as aioredis

            self._client = aioredis.from_url(settings.redis_url, decode_responses=True)
        return self._client

    async def alert(self, kind: str, alert: dict):
        client = self._redis()
        if client is None or not alert.get("houseId"):
            return
        message = json.dumps({"type": f"alert.{kind}", "data": alert})
        try:
            await client.publish(f"evt:house:{alert['houseId']}", message)
        except Exception as exc:  # Redis down: the alert itself is already saved
            log.warning("redis publish failed: %s", exc)


class Hub:
    def __init__(self):
        self._clients: list[WebSocket] = []
        self._lock = asyncio.Lock()
        self.redis = RedisPublisher()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        async with self._lock:
            self._clients.append(ws)

    async def disconnect(self, ws: WebSocket):
        async with self._lock:
            if ws in self._clients:
                self._clients.remove(ws)

    async def broadcast(self, event: str, payload: Any, kind: str = "updated"):
        """kind applies to "alert" events: "created" for a new alert, "updated" for a merge or a status change."""
        if event == "alert":
            await self.redis.alert(kind, payload)
        message = json.dumps({"event": event, "payload": payload})
        async with self._lock:
            dead = []
            for ws in self._clients:
                try:
                    await ws.send_text(message)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                self._clients.remove(ws)


hub = Hub()

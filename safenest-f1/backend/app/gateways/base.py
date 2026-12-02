"""Base of F2Gateway, F3Gateway, F4Gateway (Fig. 6): the only place a neighbor is called.

Every call: 2 s timeout, one retry for reads, and a circuit breaker that opens after 5 failures in
30 seconds and stays open for 30 seconds (paper 2.4.2).
"""
import time

import httpx

from app.config import settings
from app.errors import ApiError


class Breaker:
    def __init__(self, max_failures: int = 5, window: float = 30.0, open_for: float = 30.0):
        self.max_failures, self.window, self.open_for = max_failures, window, open_for
        self.failures: list[float] = []
        self.opened_at: float | None = None

    def allow(self) -> bool:
        if self.opened_at is None:
            return True
        if time.monotonic() - self.opened_at >= self.open_for:
            self.opened_at = None          # half-open: let one call through
            self.failures.clear()
            return True
        return False

    def record_success(self):
        self.failures.clear()

    def record_failure(self):
        now = time.monotonic()
        self.failures = [t for t in self.failures if now - t < self.window] + [now]
        if len(self.failures) >= self.max_failures:
            self.opened_at = now

    @property
    def state(self) -> str:
        return "open" if self.opened_at is not None and not self.allow() else "closed"


class NeighborDown(Exception):
    """A neighbor failed or the breaker is open. Services turn this into partial data or a 502."""


class Gateway:
    name = "neighbor"
    prefix = ""  # path of the stub inside the in-process stubs app

    def __init__(self, base_url: str):
        self.breaker = Breaker()
        if base_url == "local":
            from stubs.main import app as stubs_app  # in-process stubs (dev-lite and tests)
            transport = httpx.ASGITransport(app=stubs_app)
            self.http = httpx.AsyncClient(transport=transport, base_url="http://stubs" + self.prefix,
                                          timeout=settings.neighbor_timeout)
        else:
            self.http = httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=settings.neighbor_timeout)

    async def call(self, method: str, path: str, **kw):
        """Return parsed JSON (or None for 204). Raises NeighborDown on network/5xx failure and
        ApiError for 4xx answers, so the router can pass the neighbor's verdict to the user."""
        if not self.breaker.allow():
            raise NeighborDown(f"{self.name} circuit open")
        tries = 2 if method == "GET" else 1
        last: Exception | None = None
        auth = self.auth_headers()
        if auth:
            kw["headers"] = {**auth, **(kw.get("headers") or {})}
        for _ in range(tries):
            try:
                r = await self.http.request(method, path, **kw)
            except (httpx.TransportError, httpx.TimeoutException) as e:
                last = e
                continue
            if r.status_code >= 500:
                last = NeighborDown(f"{self.name} answered {r.status_code}")
                continue
            self.breaker.record_success()
            if r.status_code >= 400:
                detail = r.text
                if r.headers.get("content-type", "").startswith("application/json"):
                    body = r.json()      # FastAPI {"detail": ...}; the alert monitor {"error", "message"}
                    detail = (body.get("detail") or body.get("message") or detail) if isinstance(body, dict) else detail
                raise ApiError(r.status_code, f"{self.name}: {detail}")
            return r.json() if r.content else None
        self.breaker.record_failure()
        raise NeighborDown(str(last))

    def auth_headers(self) -> dict:
        """Headers that identify the caller to the neighbor (none by default)."""
        return {}

    async def up(self) -> bool:
        try:
            await self.call("GET", self.health_path)
            return True
        except Exception:
            return False

    health_path = "/"

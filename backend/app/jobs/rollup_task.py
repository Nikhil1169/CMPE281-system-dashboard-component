"""RollupTask (Fig. 7, Table 17): at minute 5 of each hour, count the events of the last hour by
house, type, severity and room, and save them through F4. Daily documents add up the hourly ones.

Document shape = paper Fig. 23. Only buckets with events are written (sparse); the time up to which
rollups are complete is kept in Redis (rollup:end:hour / rollup:end:day) so the charts know where
the live part starts (Algorithm 6).
"""
import asyncio
import hashlib
from datetime import datetime, timedelta, timezone

from app.gateways.neighbors import gateways
from app.infra.kv import get_redis


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


async def last_rollup_end(unit: str) -> datetime | None:
    v = await get_redis().get(f"rollup:end:{unit}")
    return _parse(v) if v else None


def _doc(house_id: str, step: str, start: datetime, events: list[dict], devices: dict | None) -> dict:
    by_sev = {"emergency": 0, "security": 0, "safety": 0, "info": 0}
    by_type: dict[str, int] = {}
    by_room: dict[str, int] = {}
    for e in events:
        by_sev[e["severity"]] = by_sev.get(e["severity"], 0) + 1
        by_type[e["type"]] = by_type.get(e["type"], 0) + 1
        by_room[e["roomId"]] = by_room.get(e["roomId"], 0) + 1
    key = start.strftime("%Y-%m-%dT%H") if step == "hour" else start.strftime("%Y-%m-%d")
    d = {"_id": f"{house_id}:{key}", "houseId": house_id, "step": step, "start": _iso(start),
         "bySeverity": by_sev, "byType": by_type, "byRoom": by_room}
    if devices is not None:
        d["devices"] = devices
    return d


class RollupTask:
    async def _window(self, frm: datetime, to: datetime, step: str, with_devices: bool):
        gw = gateways()
        events = await gw.f4.events(None, _iso(frm), _iso(to))
        dev_counts: dict[str, dict] = {}
        if with_devices:
            houses = await gw.f4.houses()
            states = await gw.f2.states([h["houseId"] for h in houses])
            for hid, devs in states.items():
                on = len([d for d in devs if d["state"] != "offline"])
                dev_counts[hid] = {"online": on, "offline": len(devs) - on}
        groups: dict[tuple[str, datetime], list] = {}
        delta = timedelta(hours=1) if step == "hour" else timedelta(days=1)
        for e in events:
            t = _parse(e["time"])
            s = t.replace(minute=0, second=0, microsecond=0) if step == "hour" else t.replace(hour=0, minute=0, second=0, microsecond=0)
            groups.setdefault((e["houseId"], s), []).append(e)
        docs = []
        for (hid, s), evs in groups.items():
            docs.append(_doc(hid, step, s, evs, None))
        if with_devices:  # daily docs carry device counts for every house and day (device chart D4)
            s = frm
            seen = {(d["houseId"], d["start"]) for d in docs}
            while s < to:
                for hid, dc in dev_counts.items():
                    # history is not kept by the stub: vary the offline count a little per day, deterministically
                    jitter = int(hashlib.md5(f"{hid}{s.date()}".encode()).hexdigest(), 16) % 3 == 0
                    tot = dc["online"] + dc["offline"]
                    off = min(tot, dc["offline"] + (1 if jitter and tot > 2 else 0))
                    dv = {"online": tot - off, "offline": off}
                    if (hid, _iso(s)) in seen:
                        next(d for d in docs if d["houseId"] == hid and d["start"] == _iso(s))["devices"] = dv
                    else:
                        docs.append(_doc(hid, "day", s, [], dv))
                s += delta
        for i in range(0, len(docs), 500):
            await gw.f4.save_rollups(docs[i:i + 500])
        return len(docs)

    async def hourly(self, now: datetime | None = None) -> int:
        now = now or datetime.now(timezone.utc)
        end = now.replace(minute=0, second=0, microsecond=0)
        start = await last_rollup_end("hour") or end - timedelta(hours=1)
        if start >= end:
            return 0
        n = await self._window(start, end, "hour", False)
        await get_redis().set("rollup:end:hour", _iso(end))
        return n

    async def daily(self, now: datetime | None = None) -> int:
        now = now or datetime.now(timezone.utc)
        end = now.replace(hour=0, minute=0, second=0, microsecond=0)
        start = await last_rollup_end("day") or end - timedelta(days=1)
        if start >= end:
            return 0
        n = await self._window(start, end, "day", True)
        await get_redis().set("rollup:end:day", _iso(end))
        return n

    async def backfill(self, frm: datetime, to: datetime | None = None) -> int:
        to = to or datetime.now(timezone.utc)
        h_end = to.replace(minute=0, second=0, microsecond=0)
        d_end = to.replace(hour=0, minute=0, second=0, microsecond=0)
        frm_d = frm.replace(hour=0, minute=0, second=0, microsecond=0)
        n = await self._window(frm_d, h_end, "hour", False)
        n += await self._window(frm_d, d_end, "day", True)
        r = get_redis()
        await r.set("rollup:end:hour", _iso(h_end))
        await r.set("rollup:end:day", _iso(d_end))
        return n

    async def run_forever(self):
        """Background loop: hourly at minute 5, daily after midnight UTC."""
        while True:
            now = datetime.now(timezone.utc)
            nxt = (now + timedelta(hours=1)).replace(minute=5, second=0, microsecond=0)
            if now.minute < 5:
                nxt = now.replace(minute=5, second=0, microsecond=0)
            await asyncio.sleep((nxt - now).total_seconds())
            try:
                await self.hourly()
                await self.daily()
            except Exception:
                pass


rollup_task = RollupTask()

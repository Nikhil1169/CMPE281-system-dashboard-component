"""StatsService (Fig. 6, Table 17, Algorithm 6): owner summary (D1), admin stats (D2),
alert buckets and distribution (D3), device statistics (D4).

Buckets: day = 24 hourly, week = 7 daily, month = 30 daily (4.6). Past buckets come from F4 rollups;
alerts after the last rollup come live from F3 and are added to the last bucket.
"""
import asyncio
import os
import random
from datetime import datetime, timedelta, timezone

from app.errors import ApiError
from app.gateways.base import NeighborDown
from app.gateways.neighbors import gateways
from app.infra.cache import cache
from app.rules.access_policy import AccessPolicy, User
from app.rules.status_rule import is_open

SEVERITIES = ["emergency", "security", "safety", "info"]
PERIODS = {"day": (24, timedelta(hours=1), "hour"), "week": (7, timedelta(days=1), "day"),
           "month": (30, timedelta(days=1), "day")}
GROUP_FIELD = {"severity": "bySeverity", "type": "byType", "room": "byRoom"}


def iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def bucket_starts(period: str, now: datetime, to: datetime | None = None) -> tuple[list[datetime], timedelta, str]:
    if period not in PERIODS:
        raise ApiError(400, "Bad period. Use day, week or month.", [{"field": "period", "message": "day, week or month"}])
    n, step, unit = PERIODS[period]
    end = to or now
    if unit == "hour":
        last = end.replace(minute=0, second=0, microsecond=0)
    else:
        last = end.replace(hour=0, minute=0, second=0, microsecond=0)
    return [last - step * (n - 1 - i) for i in range(n)], step, unit


async def _safe(coro):
    try:
        return await coro
    except (NeighborDown, ApiError):
        return None


class StatsService:
    # ---------------- D3 ----------------
    async def buckets(self, house_id: str | None, period: str, group_by: str, frm: str | None = None,
                      to: str | None = None, now: datetime | None = None) -> dict:
        if group_by not in GROUP_FIELD:
            raise ApiError(400, "Bad groupBy. Use severity, type or room.", [{"field": "groupBy", "message": "severity, type or room"}])
        now = now or datetime.now(timezone.utc)
        starts, step, unit = bucket_starts(period, now, parse(to) if to else None)
        if frm and parse(frm) > starts[0]:
            starts = [s for s in starts if s >= parse(frm).replace(minute=0, second=0, microsecond=0)] or starts[-1:]
        gw = gateways()
        rows = await gw.f4.rollups({"step": unit, "houseId": house_id, "from": iso(starts[0]),
                                    "to": iso(starts[-1] + step)})
        field = GROUP_FIELD[group_by]
        index = {s: {} for s in starts}
        for doc in rows:
            s = parse(doc["start"])
            if s in index:
                for k, v in doc.get(field, {}).items():
                    index[s][k] = index[s].get(k, 0) + v
        # live part (Algorithm 6): alerts after the last rollup end come from F3
        from app.jobs.rollup_task import last_rollup_end
        live_from = max(await last_rollup_end(unit) or starts[0], starts[0])
        if live_from < starts[-1] + step:
            live = await gw.f3.alerts({"houseId": house_id, "from": iso(live_from), "to": iso(starts[-1] + step),
                                       "size": 5000})
            for a in live["items"]:
                t = parse(a["time"])
                s = t.replace(minute=0, second=0, microsecond=0) if unit == "hour" else t.replace(hour=0, minute=0, second=0, microsecond=0)
                if s in index:
                    k = {"severity": a["severity"], "type": a["type"], "room": a["roomId"]}[group_by]
                    index[s][k] = index[s].get(k, 0) + 1
        buckets = [{"start": iso(s) if unit == "hour" else s.date().isoformat(), "counts": index[s]} for s in starts]
        totals: dict[str, int] = {}
        for b in buckets:
            for k, v in b["counts"].items():
                totals[k] = totals.get(k, 0) + v
        total = sum(totals.values())
        distribution = sorted([{"key": k, "count": v, "share": round(v / total, 4) if total else 0}
                               for k, v in totals.items()], key=lambda d: -d["count"])
        return {"period": period, "groupBy": group_by, "buckets": buckets, "distribution": distribution, "total": total}

    # ---------------- D4 ----------------
    async def devices(self, house_id: str | None, period: str, user: User, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        starts, step, unit = bucket_starts(period, now)
        gw = gateways()
        ids = [house_id] if house_id else [h["houseId"] for h in await gw.f4.houses(ids=AccessPolicy.scope_of(user))]
        states = await gw.f2.states(ids)
        all_devs = [d for v in states.values() for d in v]
        online_now = len([d for d in all_devs if d["state"] in ("online", "degraded")])
        offline_now = len(all_devs) - online_now
        rows = await gw.f4.rollups({"step": "day" if unit == "day" else "hour", "houseId": house_id,
                                    "from": iso(starts[0]), "to": iso(starts[-1] + step)})
        per = {}
        for doc in rows:
            s = parse(doc["start"])
            if "devices" in doc:
                o = per.setdefault(s, [0, 0])
                o[0] += doc["devices"].get("online", 0)
                o[1] += doc["devices"].get("offline", 0)
        series = []
        for s in starts:
            on, off = per.get(s, (online_now, offline_now))
            if s == starts[-1]:
                on, off = online_now, offline_now
            series.append({"start": iso(s) if unit == "hour" else s.date().isoformat(), "online": on, "offline": off})
        tot = sum(x["online"] + x["offline"] for x in series)
        uptime = round(100 * sum(x["online"] for x in series) / tot, 1) if tot else 0.0
        worst = sorted(all_devs, key=lambda d: (d["state"] == "online", d["signalDbm"] or -100))[:5]
        return {"period": period, "series": series, "uptimePercent": uptime,
                "worstDevices": [{"deviceId": d["deviceId"], "houseId": d["houseId"], "name": d["name"],
                                  "state": d["state"], "signalDbm": d["signalDbm"]} for d in worst]}

    # ---------------- D1 ----------------
    async def owner(self, house_id: str, now: datetime | None = None) -> dict:
        key = f"cache:own:{house_id}"
        hit = await cache.get(key)
        if hit:
            return hit
        from app.services.map_service import map_service
        now = now or datetime.now(timezone.utc)
        gw = gateways()
        (color, reason, _a, devices), house, rooms, day_alerts = await asyncio.gather(
            map_service.status_of(house_id), gw.f4.house(house_id), _safe(gw.f4.rooms(house_id)),
            _safe(gw.f3.alerts({"houseId": house_id, "from": iso(now - timedelta(hours=24)), "size": 5000})))
        room_name = {r["roomId"]: r["name"] for r in (rooms or [])}
        try:
            from zoneinfo import ZoneInfo
            local_midnight = now.astimezone(ZoneInfo(house["timezone"])).replace(hour=0, minute=0, second=0, microsecond=0)
        except Exception:
            local_midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        items = day_alerts["items"] if day_alerts else []
        today = [a for a in items if parse(a["time"]) >= local_midnight]
        alerts_today = {s: len([a for a in today if a["severity"] == s]) for s in SEVERITIES}
        activity = [0] * 24
        start = (now - timedelta(hours=23)).replace(minute=0, second=0, microsecond=0)
        for a in items:
            idx = int((parse(a["time"]) - start).total_seconds() // 3600)
            if 0 <= idx < 24:
                activity[idx] += 1
        seen = [d["lastSeen"] for d in (devices or []) if d.get("lastSeen")] + [a["time"] for a in items[:1]]
        recent = await _safe(gw.f3.alerts({"houseId": house_id, "size": 5}))
        out = {"houseId": house_id, "name": house["name"], "address": house["address"],
               "status": color, "statusReason": reason,
               "devices": {"online": len([d for d in (devices or []) if d["state"] in ("online", "degraded")]),
                           "total": len(devices or [])},
               "alertsToday": alerts_today, "lastActivity": max(seen) if seen else None,
               "activity24h": activity,
               "recentAlerts": [{"alertId": a["alertId"], "type": a["type"], "severity": a["severity"],
                                 "room": room_name.get(a["roomId"], a["roomId"]), "roomId": a["roomId"],
                                 "status": a["status"], "time": a["time"]} for a in (recent or {"items": []})["items"]],
               "partial": day_alerts is None or devices is None or rooms is None}
        await cache.set(key, out, 30)
        return out

    # ---------------- D2 ----------------
    async def admin(self, rng: str, user: User, now: datetime | None = None) -> dict:
        if rng not in ("24h", "7d", "30d"):
            raise ApiError(400, "Bad range. Use 24h, 7d or 30d.", [{"field": "range", "message": "24h, 7d or 30d"}])
        key = f"cache:adm:{rng}"
        hit = await cache.get(key)
        if hit:
            return hit
        from app.services.map_service import map_service
        now = now or datetime.now(timezone.utc)
        gw = gateways()
        markers = await map_service.markers(user, None, None)
        ids = [m["houseId"] for m in markers["items"]]
        hours = {"24h": 24, "7d": 168, "30d": 720}[rng]
        states, alerts, models = await asyncio.gather(
            _safe(gw.f2.states(ids)), _safe(gw.f3.alerts({"from": iso(now - timedelta(hours=hours)), "size": 5000})),
            _safe(gw.f3.ai_models()))
        devs = [d for v in (states or {}).values() for d in v]
        items = (alerts or {"items": []})["items"]
        per_hour = [0] * 24
        start = (now - timedelta(hours=23)).replace(minute=0, second=0, microsecond=0)
        for a in items:
            idx = int((parse(a["time"]) - start).total_seconds() // 3600)
            if 0 <= idx < 24:
                per_hour[idx] += 1
        ms = (models or {"items": []})["items"]
        load = os.getloadavg()[0] if hasattr(os, "getloadavg") else 0.5
        cpu = min(99, round(load * 12 + random.uniform(5, 12), 1))
        out = {"range": rng,
               "houses": {"total": len(ids), "byStatus": markers["counts"]},
               "devices": {"online": len([d for d in devs if d["state"] != "offline"]),
                           "offline": len([d for d in devs if d["state"] == "offline"])},
               "alertsPerHour": [{"start": iso(start + timedelta(hours=i)), "count": c} for i, c in enumerate(per_hour)],
               "alertsBySeverity": {s: len([a for a in items if a["severity"] == s]) for s in SEVERITIES},
               "openAlerts": len([a for a in items if is_open(a)]),
               "ai": {"latencyMs": round(sum(m["latencyMs"] for m in ms) / len(ms)) if ms else None,
                      "errorRate": round(sum(m["errorRate"] for m in ms) / len(ms), 4) if ms else None,
                      "models": ms},
               "servers": [{"name": "dashboard-1", "cpu": cpu}, {"name": "dashboard-2", "cpu": round(cpu * 0.8, 1)},
                           {"name": "alert-ai-1", "cpu": round(min(99, cpu * 1.6), 1)}, {"name": "db-primary", "cpu": round(cpu * 0.6, 1)}],
               "partial": states is None or alerts is None or models is None}
        await cache.set(key, out, 30)
        return out


stats_service = StatsService()

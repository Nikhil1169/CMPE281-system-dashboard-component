"""Unit tests of the other backend functions of Table 17: circuit breaker, overlap check, geocoder,
ReportBuilder file formats, signed links, bucket math and the live hub."""
import asyncio
import json
import time
from datetime import datetime, timezone

import pytest

from app.gateways.base import Breaker
from app.jobs.report_builder import CSV_COLUMNS, ReportBuilder
from app.services.house_service import rooms_overlap
from app.services.map_service import geocode
from app.services.stats_service import bucket_starts


class TestBreaker:
    def test_opens_after_5_failures_in_30s(self):
        b = Breaker()
        for _ in range(4):
            b.record_failure()
        assert b.allow()
        b.record_failure()
        assert not b.allow() and b.state == "open"

    def test_success_resets(self):
        b = Breaker()
        for _ in range(4):
            b.record_failure()
        b.record_success()
        b.record_failure()
        assert b.allow()

    def test_half_open_after_open_time(self):
        b = Breaker(open_for=0.05)
        for _ in range(5):
            b.record_failure()
        assert not b.allow()
        time.sleep(0.06)
        assert b.allow()


class TestOverlap:
    def r(self, i, x, y, w, h, floor=1):
        return {"roomId": i, "x": x, "y": y, "w": w, "h": h, "floor": floor}

    def test_touching_rooms_do_not_overlap(self):
        assert rooms_overlap([self.r("A", 0, 0, .5, .5), self.r("B", .5, 0, .5, .5)]) is None

    def test_overlap_found(self):
        assert rooms_overlap([self.r("A", 0, 0, .5, .5), self.r("B", .4, .4, .5, .5)]) == ("A", "B")

    def test_other_floor_ignored(self):
        assert rooms_overlap([self.r("A", 0, 0, .5, .5), self.r("B", 0, 0, .5, .5, floor=2)]) is None


class TestGeocode:
    def test_known_street(self):
        lat, lng = geocode("120 S 10th St", "San Jose")
        assert 37.2 < lat < 37.5 and -122.1 < lng < -121.7

    def test_unknown_street(self):
        assert geocode("1 Nowhere Lane", "San Jose") is None


ALERTS = [{"time": "2026-11-01T03:14:07Z", "houseId": "H-1042", "roomId": "R-12", "type": "glass_break",
           "severity": "emergency", "status": "resolved", "acknowledgedBy": "Rosa", "resolvedAt": "2026-11-01T03:20:00Z"},
          {"time": "2026-11-01T05:00:00Z", "houseId": "H-1042", "roomId": "R-14", "type": "cough",
           "severity": "info", "status": "false_alarm", "acknowledgedBy": None, "resolvedAt": None}]


class TestReportBuilder:
    def test_csv_format_of_3_8_5(self):
        text = ReportBuilder().csv(ALERTS, {"R-12": "Kitchen"}).decode()
        lines = text.strip().splitlines()
        assert lines[0] == ",".join(f'"{c}"' for c in CSV_COLUMNS)
        assert lines[1].startswith('"2026-11-01T03:14:07Z","H-1042","Kitchen","glass_break","emergency"')
        assert len(lines) == 3

    def test_pdf_is_a_pdf(self):
        data = ReportBuilder().pdf(ALERTS, {}, "Home H-1042", "Weekly")
        assert data[:4] == b"%PDF" and len(data) > 1500

    def test_pdf_empty_range(self):
        assert ReportBuilder().pdf([], {}, "Home", "Daily")[:4] == b"%PDF"


class TestSignedLinks:
    def test_disk_link_valid_then_tampered(self, tmp_path, monkeypatch):
        from app.config import settings
        from app.infra.storage import DiskStorage
        monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
        st = DiskStorage()
        st.put("reports/U/R-1.csv", b"x", "text/csv")
        url = st.signed_url("reports/U/R-1.csv")
        q = dict(p.split("=") for p in url.split("?")[1].split("&"))
        assert st.verify("reports/U/R-1.csv", int(q["exp"]), q["sig"])
        assert not st.verify("reports/U/R-2.csv", int(q["exp"]), q["sig"])
        assert not st.verify("reports/U/R-1.csv", int(time.time()) - 1, q["sig"])
        assert int(q["exp"]) - time.time() <= 300


class TestBuckets:
    now = datetime(2026, 11, 1, 15, 40, tzinfo=timezone.utc)

    @pytest.mark.parametrize("period,n", [("day", 24), ("week", 7), ("month", 30)])
    def test_bucket_counts_of_4_6(self, period, n):
        starts, _, unit = bucket_starts(period, self.now)
        assert len(starts) == n
        assert unit == ("hour" if period == "day" else "day")
        assert starts[-1] <= self.now

    def test_bad_period(self):
        from app.errors import ApiError
        with pytest.raises(ApiError) as e:
            bucket_starts("year", self.now)
        assert e.value.status == 400


class FakeWS:
    def __init__(self):
        self.sent = []

    async def send_text(self, t):
        self.sent.append(json.loads(t))

    async def close(self, code=1000):
        pass


class TestLiveHub:
    @pytest.fixture(autouse=True)
    def own_redis(self, monkeypatch):
        from fakeredis import FakeServer
        from fakeredis import aioredis as fa
        import app.live.live_hub as lh
        r = fa.FakeRedis(server=FakeServer(), decode_responses=True)
        monkeypatch.setattr(lh, "get_redis", lambda: r)

    async def test_publish_seq_replay_and_scope(self):
        from app.live.live_hub import Connection, LiveHub
        from app.rules.access_policy import User
        hub = LiveHub()
        mine = Connection(FakeWS(), User("U-1", "o", "", "owner", ["H-1"]))
        other = Connection(FakeWS(), User("U-2", "o", "", "owner", ["H-2"]))
        for c in (mine, other):
            await hub.accept(c)
        assert await hub.subscribe(mine, ["houses:mine", "system", "house:H-9"]) == ["houses:mine"]
        await hub.subscribe(other, ["houses:mine"])
        m1 = await hub.publish("house:H-1", "alert.created", {"alertId": "A-1"})
        m2 = await hub.publish("house:H-1", "alert.updated", {"alertId": "A-1"})
        await asyncio.sleep(0.05)
        assert (m1["seq"], m2["seq"]) == (1, 2) and set(m1) == {"seq", "ts", "topic", "type", "data"}
        assert [m["type"] for m in mine.ws.sent] == ["alert.created", "alert.updated"]
        assert other.ws.sent == []                       # never sees a house it may not see
        late = Connection(FakeWS(), User("U-1", "o", "", "owner", ["H-1"]))
        await hub.accept(late)
        assert await hub.resume(late, {"house:H-1": 1}) == 1
        assert await hub.resume(late, {"house:H-2": 0}) == 0   # not allowed: nothing replayed
        for c in (mine, other, late):
            hub.remove(c)

    async def test_slow_connection_drops_stats_tick_not_alerts(self):
        from app.live.live_hub import SLOW_QUEUE, Connection, LiveHub
        from app.rules.access_policy import User
        hub = LiveHub()
        c = Connection(FakeWS(), User("U-3", "s", "", "staff", []))
        hub.conns.add(c)  # no writer task: the queue fills up
        c.topics = {"system", "houses:mine"}
        for _ in range(SLOW_QUEUE + 1):
            await c.out.put({})
        before = c.out.qsize()
        await hub.publish("system", "stats.tick", {})
        assert c.out.qsize() == before
        await hub.publish("house:H-1", "alert.created", {})
        assert c.out.qsize() == before + 1

"""API checks (paper Table 28): tokens, role codes, house scope and status codes. Fakes replace F4, Redis and MQTT."""
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import settings
from app.core import DeviceManager
from tests.test_core import FakeBus, FakeEvents, FakeF3, FakeF4, dev


def tok(role, houses=(), aud="f2"):
    now = int(time.time())
    return {"authorization": "Bearer " + jwt.encode(
        {"sub": "u1", "role": role, "houses": list(houses), "aud": aud, "iat": now, "exp": now + 60},
        settings.jwt_secret, algorithm="HS256")}


@pytest.fixture
def api(monkeypatch):
    dm = DeviceManager(FakeF4([dev(), dev("D-2", state="offline"), dev("D-9", house="H-2")]), FakeF3(), FakeEvents(),
                       FakeBus())
    import asyncio
    asyncio.run(dm.load())
    monkeypatch.setattr(main, "dm", dm)
    return TestClient(main.app), dm      # no `with`: the lifespan (broker, loops) does not start


def test_token_is_required_and_audience_checked(api):
    c, _ = api
    assert c.get("/api/v1/houses/H-1/devices").status_code == 401
    assert c.get("/api/v1/houses/H-1/devices", headers=tok("staff", aud="f4")).status_code == 401


def test_owner_sees_only_own_home(api):
    c, _ = api
    r = c.get("/api/v1/houses/H-1/devices", headers=tok("owner", ["H-1"]))
    assert r.status_code == 200 and r.json()["total"] == 2
    assert "keyHash" not in r.json()["items"][0]                      # secrets never leave F2
    assert c.get("/api/v1/houses/H-2/devices", headers=tok("owner", ["H-1"])).status_code == 403
    assert c.get("/api/v1/devices/D-9", headers=tok("owner", ["H-1"])).status_code == 403
    r = c.get("/api/v1/devices/state", params={"houseIds": "H-1,H-2"}, headers=tok("owner", ["H-1"]))
    assert list(r.json()["byHouse"]) == ["H-1"]


def test_roles_follow_table_28(api):
    c, _ = api
    body = {"type": "camera", "roomId": "R-1"}
    assert c.post("/api/v1/houses/H-1/devices", json=body, headers=tok("owner", ["H-1"])).status_code == 403
    r = c.post("/api/v1/houses/H-1/devices", json=body, headers=tok("device_team", ["H-1"]))
    assert c.post("/api/v1/houses/H-2/devices", json=body, headers=tok("device_team", ["H-1"])).status_code == 403
    assert r.status_code == 201 and r.json()["mqtt"]["topicPrefix"].startswith("sn/H-1/")
    assert c.post("/api/v1/devices/D-1/commands", json={"cmd": "reboot"},
                  headers=tok("owner", ["H-1"])).status_code == 403
    assert c.post("/api/v1/devices/D-1/credentials/rotate", headers=tok("service")).status_code == 403


def test_status_codes(api):
    c, dm = api
    h = tok("staff")
    assert c.get("/api/v1/devices/D-404", headers=h).status_code == 404
    assert c.post("/api/v1/devices/D-2/commands", json={"cmd": "reboot"}, headers=h).status_code == 409   # offline
    assert c.post("/api/v1/devices/D-1/commands", json={"cmd": "reboot"}, headers=h).status_code == 202
    assert c.put("/api/v1/devices/D-1/config", json={"sensitivity": 9}, headers=h).status_code == 400
    r = c.put("/api/v1/devices/D-1/config", json={"sensitivity": 3}, headers=h)
    assert r.status_code == 202 and r.json()["applyState"] == "pending"
    assert c.post("/api/v1/devices/D-1/config/rollback", json={}, headers=h).status_code == 400
    assert c.delete("/api/v1/devices/D-1", headers=h).status_code == 400                         # reason required
    assert c.delete("/api/v1/devices/D-1", params={"reason": "broken unit"}, headers=h).status_code == 204
    assert c.get("/api/v1/devices/D-1", headers=h).status_code == 404
    assert c.get("/api/v1/houses/H-1/gateway", headers=h).status_code == 404                     # none reported


def test_offline_device_wifi_test_is_409(api):
    c, _ = api
    assert c.post("/api/v1/devices/D-2/wifi-test", headers=tok("staff")).status_code == 409


def test_health_needs_broker_and_records_not_devices(api, monkeypatch):
    c, dm = api
    dm.devices.clear()                       # a fresh install with no devices is still healthy once loaded
    assert dm.loaded

    async def ping():
        return True
    monkeypatch.setattr(dm.events, "ping", ping, raising=False)
    main.bus.connected.set()
    try:
        r = c.get("/health")
        assert r.status_code == 200 and r.json()["deps"]["f4"] == "up"
    finally:
        main.bus.connected.clear()

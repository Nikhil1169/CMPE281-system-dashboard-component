"""SafeNest platform integration: dashboard service tokens, Redis alert events, platform seed."""
import asyncio
import base64
import hashlib
import hmac
import json
import time

import fakeredis.aioredis
import pytest

from app.config import settings
from app.database import SessionLocal
from app.models import Alert, AlertRule, Contact, House, User
from app.seed import reset_and_seed

SECRET = "platform-test-secret"


def platform_token(role="owner", houses=("H-1042",), aud="f3", exp_in=60, secret=SECRET, sub="U-77"):
    def enc(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()

    head = enc({"alg": "HS256", "typ": "JWT"})
    body = enc({"sub": sub, "name": "Maria Lopez", "email": "maria@example.com", "role": role,
                "houses": list(houses), "aud": aud, "exp": time.time() + exp_in})
    sig = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{base64.urlsafe_b64encode(sig).rstrip(b'=').decode()}"


@pytest.fixture
def platform(monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret", SECRET)
    yield


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------- service tokens ----------
def test_platform_owner_token_is_scoped_to_its_houses(client, platform):
    h = bearer(platform_token(houses=["H-1042"]))
    assert client.get("/alerts", params={"houseId": "H-1042"}, headers=h).status_code == 200
    assert client.get("/alerts", params={"houseId": "H-2001"}, headers=h).status_code == 403


def test_platform_service_role_sees_every_house(client, platform):
    h = bearer(platform_token(role="service", houses=[]))
    assert client.get("/alerts", params={"houseId": "H-2001"}, headers=h).status_code == 200
    assert client.get("/alerts/open", params={"houseIds": "H-1042,H-2001"}, headers=h).status_code == 200


def test_platform_staff_token_passes_staff_only_endpoints(client, platform):
    h = bearer(platform_token(role="staff", houses=[]))
    assert client.get("/audit", headers=h).status_code == 200


@pytest.mark.parametrize("kwargs", [{"secret": "wrong"}, {"aud": "f4"}, {"exp_in": -5}])
def test_platform_token_rejected_when_forged_misaddressed_or_expired(client, platform, kwargs):
    r = client.get("/alerts", headers=bearer(platform_token(**kwargs)))
    assert r.status_code == 401


def test_platform_tokens_ignored_when_not_in_platform_mode(client):
    assert client.get("/alerts", headers=bearer(platform_token())).status_code == 401


def test_own_login_is_off_in_platform_mode(client, platform):
    assert client.post("/auth/login", json={"email": "owner@safenest.local"}).status_code == 403


def test_platform_owner_can_acknowledge_with_actor_name(client, platform, staff):
    r = client.post("/sim/scenario", params={"name": "glass"}, headers=staff)
    assert r.status_code == 200
    a = client.get("/alerts", params={"houseId": "H-1042"}, headers=staff).json()["items"][0]
    h = bearer(platform_token())
    r = client.patch(f"/alerts/{a['alertId']}", json={"action": "acknowledge", "version": a["version"]}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "acknowledged"
    assert r.json()["ackBy"] == "maria@example.com"


# ---------- Redis events (Table 39: evt:house:{id}) ----------
def test_new_alert_is_published_as_created_and_ack_as_updated(client, staff, monkeypatch):
    from app.ws import hub

    fake = fakeredis.aioredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(settings, "redis_url", "redis://fake")
    monkeypatch.setattr(hub.redis, "_client", fake)
    got = []

    async def listen_during(action):
        ps = fake.pubsub()
        await ps.psubscribe("evt:house:*")
        await action()
        for _ in range(50):
            m = await ps.get_message(ignore_subscribe_messages=True, timeout=0.05)
            if m:
                got.append((m["channel"], json.loads(m["data"])))
        await ps.aclose()

    async def create():
        await hub.broadcast("alert", {"alertId": "A-1", "houseId": "H-1042", "severity": "emergency"}, kind="created")
        await hub.broadcast("alert", {"alertId": "A-1", "houseId": "H-1042", "status": "acknowledged"})

    asyncio.run(listen_during(create))
    assert [(c, m["type"]) for c, m in got] == [("evt:house:H-1042", "alert.created"),
                                                ("evt:house:H-1042", "alert.updated")]
    assert got[0][1]["data"]["alertId"] == "A-1"


def test_publish_failure_never_breaks_the_alert_flow(monkeypatch):
    from app.ws import hub

    class Down:
        async def publish(self, *a):
            raise ConnectionError("redis down")

    monkeypatch.setattr(settings, "redis_url", "redis://down")
    monkeypatch.setattr(hub.redis, "_client", Down())
    asyncio.run(hub.broadcast("alert", {"alertId": "A-2", "houseId": "H-1042"}, kind="created"))


def test_no_publish_when_redis_is_not_configured(monkeypatch):
    from app.ws import hub

    monkeypatch.setattr(settings, "redis_url", "")
    monkeypatch.setattr(hub.redis, "_client", None)
    asyncio.run(hub.broadcast("alert", {"alertId": "A-3", "houseId": "H-1042"}, kind="created"))
    assert hub.redis._client is None


# ---------- platform seed ----------
PLATFORM_SEED = {
    "houses": [{"houseId": "H-1042", "name": "Lopez home", "timezone": "America/Los_Angeles"},
               {"houseId": "H-1050", "name": "Kim home", "timezone": "America/Los_Angeles"}],
    "rooms": [{"roomId": "H-1042-R2", "houseId": "H-1042", "name": "Kitchen"},
              {"roomId": "H-1050-R1", "houseId": "H-1050", "name": "Living room"}],
    "devices": [{"deviceId": "D-104203", "houseId": "H-1042", "roomId": "H-1042-R2", "type": "microphone",
                 "state": "online", "lastSeen": "2026-12-01T10:00:00Z"},
                {"deviceId": "D-105001", "houseId": "H-1050", "roomId": "H-1050-R1", "type": "camera",
                 "state": "offline", "lastSeen": "2026-12-01T09:00:00Z"}],
    "contacts": [{"houseId": "H-1042", "name": "Rosa Lopez", "phone": "+1555", "email": "rosa@example.com", "priority": 1}],
    "alerts": [{"alertId": "A-900", "houseId": "H-1042", "roomId": "H-1042-R2", "type": "glass_break",
                "severity": "emergency", "status": "notified", "createdAt": "2026-12-01T09:30:00Z",
                "updatedAt": "2026-12-01T09:30:00Z", "confidence": 0.93, "ackBy": None}],
}


def test_platform_seed_loads_shared_houses_rooms_devices_and_history(tmp_path, monkeypatch):
    f = tmp_path / "platform_seed.json"
    f.write_text(json.dumps(PLATFORM_SEED))
    monkeypatch.setattr(settings, "seed_file", str(f))
    reset_and_seed()
    db = SessionLocal()
    try:
        assert {h.id for h in db.query(House)} == {"H-1042", "H-1050"}
        assert db.query(User).count() == 0                      # sign-in is the dashboard's job
        a = db.query(Alert).one()
        assert (a.alert_id, a.status, a.created_at.hour) == ("A-900", "notified", 9)
        contacts = db.query(Contact).filter(Contact.house_id == "H-1050").all()
        assert [c.is_care_center for c in contacts] == [True]   # every house can still escalate
        assert db.query(AlertRule).filter(AlertRule.house_id == "H-1050").count() > 0
    finally:
        db.close()
    monkeypatch.setattr(settings, "seed_file", "")
    reset_and_seed()


def test_missing_seed_file_falls_back_to_the_standalone_demo(monkeypatch):
    monkeypatch.setattr(settings, "seed_file", "/nonexistent/platform_seed.json")
    reset_and_seed()
    db = SessionLocal()
    try:
        assert {h.id for h in db.query(House)} == {"H-1042", "H-2001"}
    finally:
        db.close()


# ---------- simulator and care-center link in the platform ----------
def test_scenarios_use_the_platform_rooms_microphone(tmp_path, monkeypatch):
    seed = {**PLATFORM_SEED,
            "rooms": PLATFORM_SEED["rooms"] + [{"roomId": "H-1042-R5", "houseId": "H-1042", "name": "Bathroom"}],
            "devices": PLATFORM_SEED["devices"] + [
                {"deviceId": "D-104299", "houseId": "H-1042", "roomId": "H-1042-R5", "type": "water_leak"},
                {"deviceId": "D-104298", "houseId": "H-1042", "roomId": "H-1042-R5", "type": "microphone"}]}
    f = tmp_path / "platform_seed.json"
    f.write_text(json.dumps(seed))
    monkeypatch.setattr(settings, "seed_file", str(f))
    monkeypatch.setattr(settings, "jwt_secret", SECRET)
    reset_and_seed()
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as c:
        staff = bearer(platform_token(role="staff", houses=[]))
        glass = c.post("/sim/scenario", params={"name": "glass"}, headers=staff).json()   # D-210 -> Kitchen mic
        assert glass["label"] == "glass_break" and glass["alertId"]
        dup = c.post("/sim/duplicate", headers=staff).json()                               # D-212 -> Bathroom mic
        assert dup["second"]["duplicate"] is True
        db = SessionLocal()
        try:
            from app.models import Event
            assert db.query(Event).filter(Event.event_id == dup["eventId"]).one().device_id == "D-104298"
        finally:
            db.close()
    monkeypatch.setattr(settings, "seed_file", "")
    reset_and_seed()


def test_care_center_link_points_where_the_platform_says(client, staff, monkeypatch):
    monkeypatch.setattr(settings, "link_url_template", "http://localhost:8080/a/f3:{alert_id}:{token}")
    r = client.post("/sim/scenario", params={"name": "glass"}, headers=staff).json()
    a = client.get(f"/alerts/{r['alertId']}", headers=staff).json()
    client.post(f"/alerts/{r['alertId']}/escalate", json={"target": "careCenter", "version": a["version"]},
                headers=staff)
    links = [n["link"] for n in client.get(f"/alerts/{r['alertId']}/notifications", headers=staff).json() if n["link"]]
    assert links and links[0].startswith(f"http://localhost:8080/a/f3:{r['alertId']}:")
    token = links[0].rsplit(":", 1)[1]
    assert client.get(f"/alerts/{r['alertId']}", params={"link": token}).json()["viewer"] == "link"

"""Endpoints added for the dashboard (F1): P1 users, P2/P3 house filters and changes, P4 rooms, P9 contacts and
subscriptions, P10 time filters, P12 rollups, P14 report jobs and preferences, P16 audit POST, P23 billing.

Like the rest of this suite it runs against the live stack, after `make seed` loaded the platform seed
(H-1042 is Maria's home, user 77).
"""
import os
import uuid

import pytest
from jose import jwt

pytestmark = pytest.mark.asyncio
SECRET = os.environ["JWT_SECRET"]


def tok(sub="77", role="owner", houses=("H-1042",), **extra):
    return {"Authorization": "Bearer " + jwt.encode({"sub": sub, "role": role, "houses": list(houses), **extra},
                                                    SECRET, algorithm="HS256")}


STAFF = tok("10", "staff", [])
MARIA = tok()
STRANGER = tok("3", "owner", ["H-9999"])


async def test_dashboard_service_token_with_audience_is_accepted(client):
    async with client as ac:
        assert (await ac.get("/api/v1/houses/H-1042", headers=tok(aud="f4"))).status_code == 200
        assert (await ac.get("/api/v1/houses/H-1042", headers=tok(aud="f3"))).status_code == 401


async def test_user_lookup_is_staff_only_and_returns_the_house_list(client):
    async with client as ac:
        r = await ac.get("/api/v1/users", params={"email": "MARIA@example.com"}, headers=STAFF)
        assert r.status_code == 200
        u = r.json()
        assert (u["id"], u["role"], u["houseIds"]) == ("77", "owner", ["H-1042"]) and u["pwHash"].startswith("$2")
        assert (await ac.get("/api/v1/users", params={"email": "maria@example.com"}, headers=MARIA)).status_code == 403
        assert (await ac.get("/api/v1/users/77", headers=MARIA)).json()["houseIds"] == ["H-1042"]   # self
        assert (await ac.get("/api/v1/users/78", headers=MARIA)).status_code == 403


async def test_house_list_filters_and_tenant_scope(client):
    async with client as ac:
        everything = (await ac.get("/api/v1/houses", params={"size": 500}, headers=STAFF)).json()
        assert everything["total"] >= 120 and len(everything["items"]) == everything["total"]
        two = (await ac.get("/api/v1/houses", params={"ids": "H-1042,H-1043"}, headers=STAFF)).json()
        assert {h["house_id"] for h in two["items"]} == {"H-1042", "H-1043"}
        assert two["items"][0]["owner_email"] and two["items"][0]["lat"]
        q = (await ac.get("/api/v1/houses", params={"q": "lopez"}, headers=STAFF)).json()
        assert any(h["house_id"] == "H-1042" for h in q["items"])
        box = (await ac.get("/api/v1/houses", params={"bbox": "-121.881,37.335,-121.879,37.337"}, headers=STAFF)).json()
        assert "H-1042" in [h["house_id"] for h in box["items"]] and len(box["items"]) < 10
        assert all(-121.881 <= h["lng"] <= -121.879 and 37.335 <= h["lat"] <= 37.337 for h in box["items"])
        own = (await ac.get("/api/v1/houses", params={"ids": "H-1042,H-1043"}, headers=MARIA)).json()
        assert [h["house_id"] for h in own["items"]] == ["H-1042"]             # the token, not the request, decides


async def test_create_update_close_a_house(client):
    addr = f"{uuid.uuid4().int % 9000 + 1000} Test Ave"
    body = {"name": "Test home", "addressLine": addr, "city": "San Jose", "state": "CA", "zip": "95112",
            "lat": 37.3, "lng": -121.9, "ownerEmail": "newowner@example.com",
            "contacts": [{"name": "Ana", "type": "emergency", "phone": "+1 408 555 0100"}]}
    async with client as ac:
        r = await ac.post("/api/v1/houses", json=body, headers=STAFF)
        assert r.status_code == 201
        h = r.json()
        assert h["owner_email"] == "newowner@example.com" and h["status"] == "active"
        assert (await ac.post("/api/v1/houses", json=body, headers=STAFF)).status_code == 409       # same address
        hid = h["house_id"]
        assert (await ac.get(f"/api/v1/houses/{hid}/contacts", headers=STAFF)).json()["items"][0]["name"] == "Ana"
        up = await ac.put(f"/api/v1/houses/{hid}", json={"name": "Renamed", "version": h["version"]}, headers=STAFF)
        assert up.status_code == 200 and up.json()["version"] == h["version"] + 1
        stale = await ac.put(f"/api/v1/houses/{hid}", json={"name": "x", "version": h["version"]}, headers=STAFF)
        assert stale.status_code == 409
        assert (await ac.delete(f"/api/v1/houses/{hid}", params={"reason": "test"}, headers=STAFF)).status_code == 204
        listed = (await ac.get("/api/v1/houses", params={"ids": hid}, headers=STAFF)).json()["items"]
        assert listed == []                                                      # closed: hidden by default
        closed = (await ac.get("/api/v1/houses", params={"ids": hid, "includeClosed": "true"}, headers=STAFF)).json()
        assert closed["items"][0]["close_reason"] == "test"


async def test_rooms_layout_and_profile(client):
    async with client as ac:
        rooms = (await ac.get("/api/v1/houses/H-1042/rooms", headers=MARIA)).json()["items"]
        assert len(rooms) == 8 and all(0 <= r["x"] <= 1 for r in rooms)
        r0 = rooms[0]
        saved = await ac.put("/api/v1/houses/H-1042/rooms", headers=MARIA,
                             json={"rooms": [{"roomId": r0["roomId"], "sensitivity": 5, "x": 0.01}]})
        back = next(r for r in saved.json()["items"] if r["roomId"] == r0["roomId"])
        assert (back["sensitivity"], back["x"], back["name"]) == (5, 0.01, r0["name"])
        await ac.put("/api/v1/houses/H-1042/rooms", headers=MARIA,
                     json={"rooms": [{"roomId": r0["roomId"], "sensitivity": r0["sensitivity"], "x": r0["x"]}]})
        assert (await ac.get("/api/v1/houses/H-1042/rooms", headers=STRANGER)).status_code == 403


async def test_subscription_needs_an_emergency_contact(client):
    async with client as ac:
        r = await ac.post("/api/v1/houses", headers=STAFF, json={
            "name": "No contacts", "addressLine": f"{uuid.uuid4().int % 9000 + 1000} Empty St", "city": "San Jose",
            "state": "CA", "zip": "95112", "lat": 37.3, "lng": -121.9})
        hid = r.json()["house_id"]
        assert (await ac.post(f"/api/v1/houses/{hid}/subscriptions", json={"serviceType": "audio"},
                              headers=STAFF)).status_code == 400
        await ac.put(f"/api/v1/houses/{hid}/contacts", headers=STAFF,
                     json={"contacts": [{"name": "Ben", "type": "emergency"}]})
        s = await ac.post(f"/api/v1/houses/{hid}/subscriptions", json={"serviceType": "audio"}, headers=STAFF)
        assert s.status_code == 201 and s.json()["status"] == "active"
        assert (await ac.post(f"/api/v1/houses/{hid}/subscriptions", json={"serviceType": "audio"},
                              headers=STAFF)).status_code == 409
        assert (await ac.delete(f"/api/v1/houses/{hid}/subscriptions/{s.json()['subId']}",
                                headers=STAFF)).status_code == 204
        await ac.delete(f"/api/v1/houses/{hid}", params={"reason": "test"}, headers=STAFF)


async def test_events_time_window_and_paging(client):
    async with client as ac:
        r = (await ac.get("/api/v1/events", params={"house_id": "H-1042", "from": "2000-01-01T00:00:00Z",
                                                   "page": 1, "size": 5}, headers=MARIA)).json()
        assert len(r["items"]) == 5 and r["total"] > 5
        none = (await ac.get("/api/v1/events", params={"house_id": "H-1042", "from": "2999-01-01T00:00:00Z",
                                                      "page": 1}, headers=MARIA)).json()
        assert none["items"] == [] and none["total"] == 0


async def test_rollups_keep_their_document_keys(client):
    doc = {"_id": "H-1042:2000-01-01T00", "houseId": "H-1042", "step": "hour", "start": "2000-01-01T00",
           "byType": {"glass_break": 2}, "count": 2}
    async with client as ac:
        assert (await ac.post("/api/v1/rollups", json={"items": [doc]}, headers=MARIA)).status_code == 201
        got = (await ac.get("/api/v1/rollups", params={"houseId": "H-1042", "from": "2000-01-01T00",
                                                       "to": "2000-01-01T01"}, headers=MARIA)).json()["items"]
        assert got == [doc]
        assert (await ac.post("/api/v1/rollups", json={"items": [{**doc, "houseId": "H-1043"}]},
                              headers=MARIA)).status_code == 403


async def test_report_jobs_and_preferences_belong_to_their_user(client):
    async with client as ac:
        j = await ac.post("/api/v1/report-jobs", headers=MARIA, json={"userId": "77", "houseId": "H-1042",
                          "type": "weekly", "from": "2026-11-01", "to": "2026-11-07", "format": "csv"})
        assert j.status_code == 201 and j.json()["status"] == "queued"
        jid = j.json()["jobId"]
        done = await ac.put(f"/api/v1/report-jobs/{jid}", headers=STAFF, json={"status": "ready", "progress": 100,
                                                                               "fileKey": "reports/77/x.csv"})
        assert done.json()["fileKey"] == "reports/77/x.csv"
        assert (await ac.get(f"/api/v1/report-jobs/{jid}", headers=tok("78", "owner", ["H-1043"]))).status_code == 403
        p = await ac.put("/api/v1/dashboard-prefs/77", headers=MARIA, json={"theme": "dark", "defaultPeriod": "month",
                                                                           "notify": {"sms": True}})
        assert p.json()["theme"] == "dark" and p.json()["notify"] == {"sms": True}
        assert (await ac.get("/api/v1/dashboard-prefs/77", headers=tok("78"))).status_code == 403


async def test_audit_post_and_billing(client):
    async with client as ac:
        a = await ac.post("/api/v1/audit-logs", headers=MARIA, json={"action": "test.ping", "target": "H-1042",
                                                                     "detail": "from the test"})
        assert a.status_code == 201
        rows = (await ac.get("/api/v1/audit-logs", params={"action": "test.ping"}, headers=STAFF)).json()["items"]
        assert rows and rows[0]["user_id"] == 77
        b = (await ac.get("/api/v1/billing/H-1042", headers=MARIA)).json()
        assert b["amount"] > 0 and len(b["invoices"]) == 3 and "audio" in b["plan"]
        assert (await ac.get("/api/v1/billing/H-1042", headers=STRANGER)).status_code == 403

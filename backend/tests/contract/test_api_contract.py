"""API contract tests: every endpoint of Tables 7, 8 and 9 (plus the F2/F3 calls the pages make through the
dashboard). Each test checks the success shape of the paper and the error codes it lists."""
import uuid

import pytest

from tests.conftest import PW, error_shape

API = "/api/v1"


# ---------------- Table 7: login, session and user ----------------
class TestA_Auth:
    def test_A1_login_shape(self, client):
        r = client.post(f"{API}/auth/login", json={"email": "maria@example.com", "password": PW})
        assert r.status_code == 200
        b = r.json()
        assert set(b) == {"accessToken", "refreshToken", "expiresIn", "user"}
        assert b["expiresIn"] == 900 and b["refreshToken"].startswith("rt_")
        assert b["user"] == {"id": "U-77", "name": "Maria Lopez", "role": "owner", "houseIds": ["H-1042"]}

    def test_A1_bad_body_400(self, client):
        r = client.post(f"{API}/auth/login", json={"email": "x"})
        assert r.status_code == 400 and error_shape(r)["code"] == "BAD_REQUEST"

    def test_A1_wrong_login_401(self, client):
        r = client.post(f"{API}/auth/login", json={"email": "maria@example.com", "password": "wrong-password"})
        assert r.status_code == 401 and error_shape(r)["code"] == "UNAUTHENTICATED"

    def test_A1_lock_after_5_failures_423(self, client):
        # a fresh user so the other tests keep working
        email = "newowner@example.com"
        codes = [client.post(f"{API}/auth/login", json={"email": email, "password": "bad-password"}).status_code for _ in range(5)]
        assert codes == [401, 401, 401, 401, 423]
        r = client.post(f"{API}/auth/login", json={"email": email, "password": PW})
        assert r.status_code == 423 and "opens again" in error_shape(r)["message"]

    def test_A2_refresh_rotates_and_reuse_ends_session(self, client):
        t = client.post(f"{API}/auth/login", json={"email": "james@example.com", "password": PW}).json()
        r1 = client.post(f"{API}/auth/refresh", json={"refreshToken": t["refreshToken"]})
        assert r1.status_code == 200 and r1.json()["refreshToken"] != t["refreshToken"]
        r2 = client.post(f"{API}/auth/refresh", json={"refreshToken": t["refreshToken"]})      # reuse
        assert r2.status_code == 401
        r3 = client.post(f"{API}/auth/refresh", json={"refreshToken": r1.json()["refreshToken"]})
        assert r3.status_code == 401                                                            # whole session ended

    def test_A3_logout_ends_both_tokens(self, client):
        t = client.post(f"{API}/auth/login", json={"email": "james@example.com", "password": PW}).json()
        h = {"authorization": "Bearer " + t["accessToken"]}
        assert client.post(f"{API}/auth/logout", headers=h, json={"refreshToken": t["refreshToken"]}).status_code == 204
        assert client.get(f"{API}/auth/me", headers=h).status_code == 401
        assert client.post(f"{API}/auth/refresh", json={"refreshToken": t["refreshToken"]}).status_code == 401

    def test_A4_me(self, client, owner):
        b = client.get(f"{API}/auth/me", headers=owner).json()
        assert {"user", "role", "houseIds", "menu", "preferences"} <= set(b)
        assert b["landing"] == "/home/H-1042"

    def test_A4_no_token_401(self, client):
        r = client.get(f"{API}/auth/me")
        assert r.status_code == 401 and error_shape(r)

    def test_A5_forgot_always_202(self, client):
        assert client.post(f"{API}/auth/password/forgot", json={"email": "nobody@nowhere.io"}).status_code == 202
        assert client.post(f"{API}/auth/password/forgot", json={"email": "maria@example.com"}).status_code == 202

    def test_A6_reset_weak_expired_and_ok(self, client):
        assert client.post(f"{API}/auth/password/reset", json={"resetToken": "x", "newPassword": "short"}).status_code == 400
        assert client.post(f"{API}/auth/password/reset", json={"resetToken": "nope", "newPassword": "long-enough-1"}).status_code == 410
        client.post(f"{API}/auth/password/forgot", json={"email": "maria@example.com"})
        link = client.get(f"{API}/dev/outbox").json()["items"][0]["link"]
        token = link.split("token=")[1]
        assert client.post(f"{API}/auth/password/reset", json={"resetToken": token, "newPassword": PW}).status_code == 204
        assert client.post(f"{API}/auth/password/reset", json={"resetToken": token, "newPassword": PW}).status_code == 410

    def test_A7_A8_preferences(self, client, owner):
        p = client.get(f"{API}/users/me/preferences", headers=owner).json()
        assert {"theme", "defaultHouseId", "defaultPeriod", "notify"} <= set(p)
        body = {"theme": "dark", "defaultHouseId": "H-1042", "defaultPeriod": "month", "notify": {"push": True, "email": False, "sms": True}}
        assert client.put(f"{API}/users/me/preferences", headers=owner, json=body).json()["theme"] == "dark"
        assert client.put(f"{API}/users/me/preferences", headers=owner, json={**body, "theme": "pink"}).status_code == 400
        assert client.put(f"{API}/users/me/preferences", headers=owner, json={**body, "defaultHouseId": "H-1001"}).status_code == 400
        client.put(f"{API}/users/me/preferences", headers=owner, json={**body, "theme": "light", "defaultPeriod": "week"})

    def test_A9_health(self, client):
        b = client.get(f"{API}/health").json()
        assert b["status"] == "up" and set(b["deps"]) == {"redis", "f2", "f3", "f4"} and "version" in b


# ---------------- Table 8: map, houses, floor plan, room monitoring ----------------
class TestH_Houses:
    def test_H1_markers_shape(self, client, staff):
        b = client.get(f"{API}/map/houses", headers=staff).json()
        assert set(b) >= {"items", "counts", "page", "size", "total"}
        assert set(b["counts"]) == {"red", "yellow", "green", "gray"}
        assert sum(b["counts"].values()) == b["total"] == 120
        it = b["items"][0]
        assert {"houseId", "name", "address", "lat", "lng", "status", "openAlerts", "devicesOnline", "devicesTotal"} <= set(it)

    def test_H1_status_filter_and_search(self, client, staff):
        b = client.get(f"{API}/map/houses", headers=staff, params={"status": "red,yellow"}).json()
        assert all(i["status"] in ("red", "yellow") for i in b["items"]) and b["total"] == b["counts"]["red"] + b["counts"]["yellow"]
        s = client.get(f"{API}/map/houses", headers=staff, params={"q": "lopez"}).json()
        assert any(i["houseId"] == "H-1042" for i in s["items"])

    def test_H1_bbox(self, client, staff):
        b = client.get(f"{API}/map/houses", headers=staff, params={"bbox": "-121.89,37.33,-121.87,37.34"}).json()
        assert any(i["houseId"] == "H-1042" for i in b["items"]) and b["total"] < 120

    def test_H1_bad_bbox_400(self, client, staff):
        assert client.get(f"{API}/map/houses", headers=staff, params={"bbox": "1,2,3"}).status_code == 400
        assert client.get(f"{API}/map/houses", headers=staff, params={"status": "blue"}).status_code == 400

    def test_H1_scope_owner_and_device_team(self, client, owner, dev):
        assert [i["houseId"] for i in client.get(f"{API}/map/houses", headers=owner).json()["items"]] == ["H-1042"]
        assert client.get(f"{API}/map/houses", headers=dev).json()["total"] == 24

    def test_H2_house_record(self, client, owner):
        b = client.get(f"{API}/houses/H-1042", headers=owner).json()
        assert {"addressLine", "city", "state", "zip", "ownerId", "timezone", "residents", "status", "version", "subscription"} <= set(b)

    def test_H2_other_house_403_and_missing_404(self, client, owner, staff):
        assert error_shape(client.get(f"{API}/houses/H-1001", headers=owner))["code"] == "FORBIDDEN"
        assert client.get(f"{API}/houses/H-9999", headers=staff).status_code == 404

    def _house(self, **kw):
        return {"name": "Test home", "addressLine": f"{uuid.uuid4().int % 9000 + 100} Story Rd", "city": "San Jose", "state": "CA", "zip": "95122",
                "residents": [{"name": "Ana"}], "contacts": [{"name": "Ana Jr", "type": "emergency", "phone": "1"}], **kw}

    def test_H3_create_geocodes_and_is_idempotent(self, client, staff):
        body = self._house(ownerEmail="maria@example.com")
        key = {"Idempotency-Key": "k-" + uuid.uuid4().hex}
        r1 = client.post(f"{API}/houses", headers={**staff, **key}, json=body)
        assert r1.status_code == 201
        r2 = client.post(f"{API}/houses", headers={**staff, **key}, json=body)
        assert r1.json()["houseId"] == r2.json()["houseId"]
        rec = r1.json()["record"]
        assert rec["lat"] and rec["lng"]
        # new home with no devices is gray until the first device reports (4.6)
        st = client.get(f"{API}/houses/{rec['houseId']}", headers=staff).json()["status"]
        assert st == "gray"
        # it gets a default room layout (room setup)
        assert len(client.get(f"{API}/houses/{rec['houseId']}/floorplan", headers=staff).json()["rooms"]) == 5

    def test_H3_same_address_409(self, client, staff):
        body = self._house()
        assert client.post(f"{API}/houses", headers=staff, json=body).status_code == 201
        assert client.post(f"{API}/houses", headers=staff, json=body).status_code == 409

    def test_H3_field_errors_400(self, client, staff):
        r = client.post(f"{API}/houses", headers=staff, json=self._house(zip="9512", contacts=[{"name": "x", "type": "family"}]))
        fields = {d["field"] for d in error_shape(r)["details"]}
        assert r.status_code == 400 and {"zip", "contacts"} <= fields

    def test_H3_geocoder_miss_asks_for_click(self, client, staff):
        r = client.post(f"{API}/houses", headers=staff, json=self._house(addressLine="1 Unknown Way"))
        assert r.status_code == 400 and error_shape(r)["code"] == "GEOCODE_FAILED"
        ok = client.post(f"{API}/houses", headers=staff, json=self._house(addressLine="1 Unknown Way", lat=37.3, lng=-121.9))
        assert ok.status_code == 201

    def test_H3_device_team_may_not_create_403(self, client, dev):
        assert client.post(f"{API}/houses", headers=dev, json=self._house()).status_code == 403

    def test_H4_update_with_version_and_409(self, client, owner):
        h = client.get(f"{API}/houses/H-1042", headers=owner).json()
        r = client.put(f"{API}/houses/H-1042", headers=owner, json={"version": h["version"], "name": "Lopez home"})
        assert r.status_code == 200 and r.json()["version"] == h["version"] + 1
        assert client.put(f"{API}/houses/H-1042", headers=owner, json={"version": h["version"], "name": "x"}).status_code == 409

    def test_H5_close_rules(self, client, staff, owner):
        assert client.delete(f"{API}/houses/H-1042", headers=owner, params={"reason": "moving"}).status_code == 403
        assert client.delete(f"{API}/houses/H-1044", headers=staff).status_code == 400          # reason required
        assert client.delete(f"{API}/houses/H-1044", headers=staff, params={"reason": "moving"}).status_code == 409  # open emergency
        hid = client.post(f"{API}/houses", headers=staff, json=self._house()).json()["houseId"]
        assert client.delete(f"{API}/houses/{hid}", headers=staff, params={"reason": "moved out"}).status_code == 204
        assert client.get(f"{API}/houses/{hid}", headers=staff).json()["status"] == "closed"

    def test_H6_floorplan_shape(self, client, owner):
        b = client.get(f"{API}/houses/H-1042/floorplan", headers=owner).json()
        assert {"floors", "rooms", "devices"} <= set(b)
        assert {"roomId", "name", "type", "x", "y", "w", "h", "status", "openAlerts"} <= set(b["rooms"][0])
        assert {"deviceId", "type", "roomId", "x", "y", "state", "signalDbm"} <= set(b["devices"][0])

    def test_H7_floorplan_write(self, client, dev, owner):
        fp = client.get(f"{API}/houses/H-1042/floorplan", headers=dev).json()
        r0 = fp["rooms"][0]
        assert client.put(f"{API}/houses/H-1042/floorplan", headers=owner, json={"rooms": []}).status_code == 403
        bad = {"rooms": [{**{k: r0[k] for k in ("roomId", "floor", "x", "y", "w", "h")}, "x": 0.3}]}
        r = client.put(f"{API}/houses/H-1042/floorplan", headers=dev, json=bad)
        assert r.status_code == 400 and "overlap" in error_shape(r)["message"]
        d0 = fp["devices"][0]
        ok = client.put(f"{API}/houses/H-1042/floorplan", headers=dev, json={"rooms": [{k: r0[k] for k in ("roomId", "floor", "x", "y", "w", "h")}],
                                                                             "devices": [{"deviceId": d0["deviceId"], "x": d0["x"], "y": d0["y"]}]})
        assert ok.status_code == 200

    def _kitchen(self, client, h):
        return next(r for r in client.get(f"{API}/houses/H-1042/floorplan", headers=h).json()["rooms"] if r["type"] == "kitchen")["roomId"]

    def test_H8_monitoring_shape(self, client, owner):
        b = client.get(f"{API}/houses/H-1042/rooms/{self._kitchen(client, owner)}/monitoring", headers=owner).json()
        assert {"audio", "camera", "schedule", "version", "applyState"} <= set(b)
        assert set(b["audio"]) == {"enabled", "sensitivity"} and set(b["camera"]) == {"enabled", "locked"}

    def test_H9_save_pending_then_409(self, client, owner):
        rid = self._kitchen(client, owner)
        p = client.get(f"{API}/houses/H-1042/rooms/{rid}/monitoring", headers=owner).json()
        body = {"audio": {"enabled": True, "sensitivity": 4}, "camera": {"enabled": False}, "version": p["version"]}
        r = client.put(f"{API}/houses/H-1042/rooms/{rid}/monitoring", headers=owner, json=body)
        assert r.status_code == 202 and r.json() == {"version": p["version"] + 1, "applyState": "pending"}
        assert client.put(f"{API}/houses/H-1042/rooms/{rid}/monitoring", headers=owner, json=body).status_code == 409

    def test_H9_bathroom_camera_locked_403(self, client, owner):
        rooms = client.get(f"{API}/houses/H-1042/floorplan", headers=owner).json()["rooms"]
        bath = next(r for r in rooms if r["type"] == "bathroom")
        assert bath["cameraLocked"] is True
        r = client.put(f"{API}/houses/H-1042/rooms/{bath['roomId']}/monitoring", headers=owner,
                       json={"audio": {"enabled": True, "sensitivity": 3}, "camera": {"enabled": True}, "version": 1})
        assert r.status_code == 403 and error_shape(r)["code"] == "LOCKED_CHOICE"

    def test_H9_bad_sensitivity_400_and_other_house_403(self, client, owner):
        rid = self._kitchen(client, owner)
        assert client.put(f"{API}/houses/H-1042/rooms/{rid}/monitoring", headers=owner,
                          json={"audio": {"enabled": True, "sensitivity": 9}, "camera": {"enabled": False}, "version": 1}).status_code == 400
        assert client.get(f"{API}/houses/H-1001/rooms/R-11/monitoring", headers=owner).status_code == 403


# ---------------- Table 9: dashboard, statistics, reports, settings ----------------
class TestD_Dashboard:
    def test_D1_owner_summary(self, client, owner):
        b = client.get(f"{API}/dashboard/owner/H-1042", headers=owner).json()
        assert {"status", "devices", "alertsToday", "lastActivity", "activity24h", "recentAlerts", "partial"} <= set(b)
        assert len(b["activity24h"]) == 24 and set(b["alertsToday"]) == {"emergency", "security", "safety", "info"}
        assert len(b["recentAlerts"]) <= 5

    def test_D1_roles(self, client, dev, owner):
        assert client.get(f"{API}/dashboard/owner/H-1042", headers=dev).status_code == 403
        assert client.get(f"{API}/dashboard/owner/H-1001", headers=owner).status_code == 403

    def test_D2_admin_stats(self, client, staff, owner):
        b = client.get(f"{API}/dashboard/admin/stats", headers=staff, params={"range": "7d"}).json()
        assert {"houses", "devices", "alertsPerHour", "alertsBySeverity", "ai", "servers"} <= set(b)
        assert {"latencyMs", "errorRate"} <= set(b["ai"]) and {"name", "cpu"} == set(b["servers"][0])
        assert client.get(f"{API}/dashboard/admin/stats", headers=staff, params={"range": "1y"}).status_code == 400
        assert client.get(f"{API}/dashboard/admin/stats", headers=owner).status_code == 403

    @pytest.mark.parametrize("period,n", [("day", 24), ("week", 7), ("month", 30)])
    @pytest.mark.parametrize("group", ["severity", "type", "room"])
    def test_D3_alert_stats(self, client, owner, period, n, group):
        b = client.get(f"{API}/stats/alerts", headers=owner, params={"houseId": "H-1042", "period": period, "groupBy": group}).json()
        assert set(b) >= {"buckets", "distribution", "total"} and len(b["buckets"]) == n
        assert sum(sum(x["counts"].values()) for x in b["buckets"]) == b["total"] == sum(d["count"] for d in b["distribution"])
        if b["total"]:
            assert abs(sum(d["share"] for d in b["distribution"]) - 1) < 0.01

    def test_D3_errors(self, client, owner, staff):
        assert client.get(f"{API}/stats/alerts", headers=owner, params={"houseId": "H-1042", "period": "year"}).status_code == 400
        assert client.get(f"{API}/stats/alerts", headers=owner, params={"houseId": "H-1001"}).status_code == 403
        assert client.get(f"{API}/stats/alerts", headers=owner).status_code == 400              # owner must name a house
        assert client.get(f"{API}/stats/alerts", headers=staff, params={"period": "week"}).status_code == 200  # staff may leave it out

    def test_D4_device_stats(self, client, owner):
        b = client.get(f"{API}/stats/devices", headers=owner, params={"houseId": "H-1042", "period": "week"}).json()
        assert {"series", "uptimePercent", "worstDevices"} <= set(b) and len(b["series"]) == 7
        assert {"start", "online", "offline"} == set(b["series"][0])

    def test_D5_D6_D7_report_lifecycle(self, client, owner):
        key = {"Idempotency-Key": "rep-" + uuid.uuid4().hex}
        body = {"type": "weekly", "houseId": "H-1042", "from": "2026-10-26", "to": "2026-11-01", "format": "csv"}
        r = client.post(f"{API}/reports", headers={**owner, **key}, json=body)
        assert r.status_code == 202 and r.json()["status"] == "queued"
        again = client.post(f"{API}/reports", headers={**owner, **key}, json=body)
        assert again.json()["jobId"] == r.json()["jobId"]
        import time
        for _ in range(50):
            s = client.get(f"{API}/reports/{r.json()['jobId']}", headers=owner).json()
            if s["status"] == "ready":
                break
            time.sleep(0.1)
        assert s["status"] == "ready" and s["downloadUrl"]
        f = client.get(s["downloadUrl"])
        assert f.status_code == 200 and f.text.startswith('"time","houseId","room"')
        assert client.get(s["downloadUrl"].replace("sig=", "sig=0")).status_code == 403
        lst = client.get(f"{API}/reports", headers=owner).json()
        assert {"items", "page", "size", "total"} <= set(lst) and lst["total"] >= 1

    def test_D5_errors(self, client, owner, dev, staff):
        base = {"type": "weekly", "houseId": "H-1042", "from": "2026-10-26", "to": "2026-11-01", "format": "pdf"}
        assert client.post(f"{API}/reports", headers=owner, json={**base, "houseId": "H-1001"}).status_code == 403
        assert client.post(f"{API}/reports", headers=owner, json={**base, "from": "2026-12-01"}).status_code == 400
        assert client.post(f"{API}/reports", headers=owner, json={**base, "format": "doc"}).status_code == 400
        assert client.post(f"{API}/reports", headers=dev, json=base).status_code == 403
        assert client.post(f"{API}/reports", headers=owner, json={**base, "houseId": "all"}).status_code == 403
        assert client.post(f"{API}/reports", headers=staff, json={**base, "houseId": "all"}).status_code == 202

    def test_D6_only_creator(self, client, owner, staff):
        job = client.post(f"{API}/reports", headers=staff, json={"type": "daily", "houseId": "H-1042", "from": "2026-11-01", "to": "2026-11-01", "format": "csv"}).json()
        assert client.get(f"{API}/reports/{job['jobId']}", headers=owner).status_code == 403

    def test_D8_D9_D10_subscriptions(self, client, owner2):
        lst = client.get(f"{API}/houses/H-1043/subscriptions", headers=owner2).json()["items"]
        assert {"subId", "serviceType", "plan", "status", "start", "end"} <= set(lst[0])
        active = {s["serviceType"] for s in lst if s["status"] == "active"}
        assert client.post(f"{API}/houses/H-1043/subscriptions", headers=owner2, json={"serviceType": "audio"}).status_code == 409 if "audio" in active else True
        sub = next(s for s in lst if s["serviceType"] == "audio")
        assert client.delete(f"{API}/houses/H-1043/subscriptions/{sub['subId']}", headers=owner2).status_code == 204
        lst2 = client.get(f"{API}/houses/H-1043/subscriptions", headers=owner2).json()["items"]
        assert next(s for s in lst2 if s["subId"] == sub["subId"])["end"]   # ends at the end of the billing month
        assert client.post(f"{API}/houses/H-1043/subscriptions", headers=owner2, json={"serviceType": "audio", "plan": "premium"}).status_code == 201
        assert client.post(f"{API}/houses/H-1043/subscriptions", headers=owner2, json={"serviceType": "radio"}).status_code == 400

    def test_D9_needs_emergency_contact(self, client, staff):
        hid = client.post(f"{API}/houses", headers=staff, json={"name": "No contact", "addressLine": "77 Tully Rd", "city": "San Jose", "state": "CA", "zip": "95111",
                                                                 "contacts": [{"name": "A", "type": "emergency"}]}).json()["houseId"]
        assert client.put(f"{API}/houses/{hid}/contacts", headers=staff, json={"contacts": [{"name": "B", "type": "family"}]}).status_code == 400
        # remove the emergency contact directly in the F4 stub, then subscribing is refused
        client.put(f"/stubs/f4/houses/{hid}/contacts", json={"contacts": [{"name": "B", "type": "family"}]})
        r = client.post(f"{API}/houses/{hid}/subscriptions", headers=staff, json={"serviceType": "video"})
        assert r.status_code == 400 and "emergency" in error_shape(r)["message"]

    def test_D11_D12_contacts(self, client, owner):
        assert client.get(f"{API}/houses/H-1042/contacts", headers=owner).json()["items"]
        body = {"contacts": [{"name": "Rosa", "type": "emergency", "phone": "+1 408 555 0100", "email": "", "priority": 1}]}
        assert client.put(f"{API}/houses/H-1042/contacts", headers=owner, json=body).json()["items"][0]["name"] == "Rosa"

    def test_D13_billing(self, client, owner):
        b = client.get(f"{API}/billing/H-1042", headers=owner, params={"month": "2026-11"}).json()
        assert {"plan", "usage", "amount", "invoices"} <= set(b) and {"clips", "alerts", "storageMb"} == set(b["usage"])
        assert client.get(f"{API}/billing/H-1001", headers=owner).status_code == 403
        assert client.get(f"{API}/billing/H-1042", headers=owner, params={"month": "Nov"}).status_code == 400


# ---------------- F2 / F3 calls through the dashboard ----------------
class TestPassThrough:
    def test_device_add_update_delete(self, client, dev, owner):
        rid = client.get(f"{API}/houses/H-1042/floorplan", headers=dev).json()["rooms"][0]["roomId"]
        assert client.post(f"{API}/houses/H-1042/devices", headers=owner, json={"type": "motion", "roomId": rid}).status_code == 403
        assert client.post(f"{API}/houses/H-1042/devices", headers=dev, json={"type": "motion", "roomId": "R-0"}).status_code == 400
        d = client.post(f"{API}/houses/H-1042/devices", headers=dev, json={"type": "motion", "roomId": rid, "name": "Test sensor"}).json()
        assert d["deviceId"].startswith("D-") and d["state"] == "online"
        assert client.put(f"{API}/devices/{d['deviceId']}", headers=dev, json={"name": "Renamed"}).json()["name"] == "Renamed"
        assert client.post(f"{API}/devices/{d['deviceId']}/wifi-test", headers=dev).json()["ok"] is True
        assert client.delete(f"{API}/devices/{d['deviceId']}", headers=dev).status_code == 400          # reason required
        assert client.delete(f"{API}/devices/{d['deviceId']}", headers=dev, params={"reason": "test"}).status_code == 204
        assert len(client.get(f"{API}/houses/H-1042/devices", headers=owner).json()["items"]) > 0

    def test_device_team_cannot_touch_unassigned(self, client, dev):
        assert client.get(f"{API}/houses/H-1110/devices", headers=dev).status_code == 403

    def test_alert_list_scope_and_actions(self, client, owner, owner2, dev, staff):
        items = client.get(f"{API}/alerts", headers=owner, params={"size": 200}).json()["items"]
        assert items and all(a["houseId"] == "H-1042" for a in items)
        open_em = client.get(f"{API}/alerts", headers=owner2, params={"houseId": "H-1044", "status": "notified"}).json()["items"]
        a = open_em[0]
        assert a["allowed"]["acknowledge"] and not a["allowed"]["resolve"]
        # Table 23: owner new -> resolve refused, acknowledge ok, then resolve ok
        assert client.patch(f"{API}/alerts/{a['alertId']}", headers=owner2, json={"action": "resolve"}).status_code == 403
        assert client.patch(f"{API}/alerts/{a['alertId']}", headers=dev, json={"action": "acknowledge"}).status_code == 404 \
            if "H-1044" not in client.get(f"{API}/auth/me", headers=dev).json()["houseIds"] else True
        assert client.patch(f"{API}/alerts/{a['alertId']}", headers=owner2, json={"action": "acknowledge"}).json()["status"] == "acknowledged"
        # someone who may not see the house gets 404 (alert hidden)
        assert client.get(f"{API}/alerts/{a['alertId']}", headers=owner).status_code == 404
        assert client.patch(f"{API}/alerts/{a['alertId']}", headers=staff, json={"action": "resolve"}).json()["status"] == "resolved"
        assert client.patch(f"{API}/alerts/{a['alertId']}", headers=staff, json={"action": "explode"}).status_code == 400

    def test_alert_detail_and_signed_clip(self, client, owner):
        a = client.get(f"{API}/alerts", headers=owner, params={"size": 1}).json()["items"][0]
        d = client.get(f"{API}/alerts/{a['alertId']}", headers=owner).json()
        from stubs.f3_alerts import SOUNDS
        assert d["clipUrl"].startswith(f"/api/v1/media/{d['type']}.mp3?exp=") and d["room"] and d["timeline"]
        assert d["clipLabel"] == SOUNDS[d["type"]]["label"] and "Wikimedia Commons" in d["clipCredit"]
        clip = client.get(d["clipUrl"])
        assert clip.status_code == 200 and clip.headers["content-type"] == "audio/mpeg"
        assert clip.content[:3] == b"ID3" or clip.content[0] == 0xFF          # MP3 header
        assert client.get(d["clipUrl"].replace("sig=", "sig=x")).status_code == 403

    def test_every_alert_type_has_its_own_labelled_recording(self):
        from stubs.f3_alerts import ALERT_TYPES, SOUNDS, SOUNDS_DIR
        assert set(SOUNDS) == set(ALERT_TYPES)
        assert len({s["file"] for s in SOUNDS.values()}) == len(SOUNDS)      # no shared clips
        for t, s in SOUNDS.items():
            assert s["file"] == f"{t}.mp3" and (SOUNDS_DIR / s["file"]).stat().st_size > 5000
            assert s["label"] and s["sources"] and all(x["license"] and x["url"] for x in s["sources"])

    def test_system_health_staff_only(self, client, staff, owner):
        b = client.get(f"{API}/system/health", headers=staff).json()
        assert {"deps", "breakers", "audit", "database"} <= set(b) and any(x["action"] == "login" for x in b["audit"])
        assert client.get(f"{API}/system/health", headers=owner).status_code == 403


# ---------------- Addition: remote-party alert link (not in the paper) ----------------
class TestAlertLink:
    def test_create_read_scope_and_expiry(self, client, owner, dev, owner2):
        import time as _t
        import jwt as _jwt
        from app.config import settings
        a = client.get(f"{API}/alerts", headers=owner, params={"size": 1}).json()["items"][0]
        r = client.post(f"{API}/alerts/{a['alertId']}/link", headers=owner)
        assert r.status_code == 201 and r.json()["url"].startswith("/a/")
        tok = r.json()["token"]
        b = client.get(f"{API}/alert-link/{tok}").json()            # no login needed
        assert b["clipUrl"].startswith(f"/api/v1/media/{b['type']}.mp3") and b["clipLabel"]
        assert b["alertId"] == a["alertId"] and b["readOnly"] is True
        assert "houseId" not in b and "address" not in b             # nothing beyond that one alert
        assert client.post(f"{API}/alerts/{a['alertId']}/link", headers=owner2).status_code == 404   # cannot see it
        assert client.post(f"{API}/alerts/{a['alertId']}/link", headers=dev).status_code == 403      # device team: no
        assert client.get(f"{API}/alert-link/garbage").status_code == 404
        old = _jwt.encode({"typ": "alert_link", "alertId": a["alertId"], "exp": int(_t.time()) - 5}, settings.jwt_secret, algorithm="HS256")
        assert client.get(f"{API}/alert-link/{old}").status_code == 410
        # a normal access token is not an alert link
        assert client.get(f"{API}/alert-link/{owner['authorization'][7:]}").status_code == 404

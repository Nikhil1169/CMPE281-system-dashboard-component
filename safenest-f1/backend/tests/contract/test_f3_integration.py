"""Integration with the real alert monitor (F3, paper section IV): the rules where the two designs meet.

- Table 23 (who may act, F1) inside Table 45 (which transition, F3), including the escalated status.
- The F3 gateway: service token per caller, L1 limits (one status, 200 per page), L5, field names, R6 hiding.
- The F3 contract the stub shares with the real service: L3 version check, L7 service limits.
"""
import jwt
import pytest

from app.config import settings
from app.gateways.actor import current_actor, service_token
from app.gateways.neighbors import f3_alert
from app.rules.access_policy import User
from app.rules.alert_actions import allowed_actions, f3_steps
from app.rules.status_rule import is_open

API = "/api/v1"


def _room(client, house_id, kind="Kitchen"):
    return next(r["roomId"] for r in client.get(f"/stubs/f4/houses/{house_id}/rooms").json()["items"] if r["name"] == kind)


def _new_alert(client, house_id="H-1042", atype="glass_break", kind="Kitchen"):
    return client.post("/stubs/f3/sim/alerts", json={"houseId": house_id, "roomId": _room(client, house_id, kind),
                                                     "type": atype}).json()


# ---------- Table 23 x Table 45 ----------
@pytest.mark.parametrize("action,status,steps", [
    ("acknowledge", "notified", ["acknowledge"]),
    ("acknowledge", "escalated", ["acknowledge"]),
    ("resolve", "acknowledged", ["resolve"]),
    ("resolve", "notified", ["acknowledge", "resolve"]),      # Table 23 R3 lets staff resolve; F3 needs ack first
    ("resolve", "escalated", ["acknowledge", "resolve"]),
    ("false_alarm", "notified", ["falseAlarm"]),              # allowed directly by Table 45
    ("false_alarm", "new", ["acknowledge", "falseAlarm"]),
    ("resolve", "resolved", ["resolve"]),                     # F3 refuses it with its own 409
])
def test_f3_steps_follow_table_45(action, status, steps):
    assert f3_steps(action, status) == steps


def test_escalated_alert_is_open_and_actionable():
    assert is_open({"status": "escalated"})                   # keeps the pin red/yellow
    assert allowed_actions("owner", True, "escalated")["acknowledge"]
    assert allowed_actions("staff", True, "escalated")["resolve"]


def test_staff_resolves_a_notified_alert_in_two_steps(client, staff):
    a = _new_alert(client)
    assert a["status"] == "notified" and a["version"] == 1
    r = client.patch(f"{API}/alerts/{a['alertId']}", headers=staff, json={"action": "resolve"})
    assert r.status_code == 200 and r.json()["status"] == "resolved"
    assert r.json()["version"] == 3                            # acknowledge, then resolve
    d = client.get(f"{API}/alerts/{a['alertId']}", headers=staff).json()
    assert d["acknowledgedBy"] == "Sam Staff" and d["resolvedAt"]
    assert [t["event"] for t in d["timeline"]][-1] == "resolved"


def test_owner_cannot_resolve_before_acknowledging(client, owner):
    a = _new_alert(client)
    r = client.patch(f"{API}/alerts/{a['alertId']}", headers=owner, json={"action": "resolve"})
    assert r.status_code == 403                                # Table 23 R1: acknowledge only


def test_other_owners_alert_is_hidden_not_forbidden(client, owner2):
    a = _new_alert(client)                                     # H-1042 belongs to Maria
    assert client.get(f"{API}/alerts/{a['alertId']}", headers=owner2).status_code == 404   # R6


# ---------- gateway ----------
def test_service_token_carries_the_callers_scope():
    owner = User(id="U-77", name="Maria Lopez", email="maria@example.com", role="owner", house_ids=["H-1042"])
    tok = current_actor.set(owner)
    try:
        c = jwt.decode(service_token("f3"), settings.jwt_secret, algorithms=["HS256"], audience="f3")
    finally:
        current_actor.reset(tok)
    assert (c["sub"], c["role"], c["houses"], c["aud"]) == ("U-77", "owner", ["H-1042"], "f3")
    assert c["exp"] - c["iat"] <= 120
    c = jwt.decode(service_token("f3"), settings.jwt_secret, algorithms=["HS256"], audience="f3")
    assert (c["role"], c["houses"]) == ("service", [])         # background work: no user


def test_f3_fields_are_named_as_in_the_dashboard_paper():
    a = f3_alert({"alertId": "A-1", "status": "resolved", "createdAt": "2026-12-01T10:00:00Z",
                  "updatedAt": "2026-12-01T10:05:00Z", "ackBy": "maria@example.com",
                  "clipUrl": "/alerts/A-1/clip?token=t", "history": [{"ts": "2026-12-01T10:02:00Z",
                                                                       "action": "acknowledge", "actor": "maria"}]})
    assert (a["time"], a["acknowledgedBy"], a["resolvedAt"]) == ("2026-12-01T10:00:00Z", "maria@example.com",
                                                                 "2026-12-01T10:05:00Z")
    assert a["clipUrl"] == "/api/v1/alerts/A-1/clip?token=t"
    assert [t["event"] for t in a["timeline"]] == ["detected", "acknowledged"]
    b = f3_alert({"alertId": "A-2", "status": "new", "createdAt": "t0", "modelVersion": "llama3.2:3b",
                  "history": [{"ts": "t0", "action": "create", "actor": "system"}]})
    assert b["timeline"] == [{"ts": "t0", "event": "detected", "by": "llama3.2:3b"}]   # F3 logs its own create
    assert a["createdAt"] == a["time"]                         # F3's own names stay too
    # an alert without a clip (seeded history, device alerts): F3 sends clipUrl null
    c = f3_alert({"alertId": "A-3", "status": "resolved", "createdAt": "t0", "clipUrl": None})
    assert c["clipUrl"] is None


def test_several_statuses_and_a_room_are_filtered_by_the_dashboard(client, owner):
    room = _room(client, "H-1042", "Bathroom")
    _new_alert(client, atype="fall", kind="Bathroom")
    r = client.get(f"{API}/alerts", headers=owner,
                   params={"houseId": "H-1042", "roomId": room, "status": "new,notified,escalated,acknowledged"})
    items = r.json()["items"]
    assert r.status_code == 200 and items
    assert all(a["roomId"] == room and is_open(a) for a in items)


def test_pages_bigger_than_l1_allows_are_read_in_parts(client, staff):
    assert client.get("/stubs/f3/alerts", params={"size": 500}).status_code == 422   # L1 limit, like the real F3
    r = client.get(f"{API}/dashboard/admin/stats", headers=staff, params={"range": "30d"})  # F3 for 5000
    assert r.status_code == 200 and r.json()["partial"] is False
    assert sum(r.json()["alertsBySeverity"].values()) > 200                         # more than one L1 page


# ---------- F3 contract shared with the real service ----------
def test_l3_refuses_a_stale_version(client):
    a = _new_alert(client)
    ok = client.patch(f"/stubs/f3/alerts/{a['alertId']}", json={"action": "acknowledge", "version": 1})
    assert ok.status_code == 200 and ok.json()["version"] == 2
    stale = client.patch(f"/stubs/f3/alerts/{a['alertId']}", json={"action": "resolve", "version": 1})
    assert stale.status_code == 409


def test_l5_lists_only_open_alerts(client):
    items = client.get("/stubs/f3/alerts/open", params={"houseIds": "H-1042"}).json()["items"]
    assert items and all(a["houseId"] == "H-1042" and is_open(a) for a in items)


def test_l7_rules_keep_service_limits_and_versions(client, owner):
    r = client.get(f"{API}/houses/H-1042/alert-rules", headers=owner).json()
    rules = [dict(x) for x in r["rules"]]
    fall = next(x for x in rules if x["label"] == "fall")
    fall["enabled"] = False
    bad = client.put(f"{API}/houses/H-1042/alert-rules", headers=owner, json={**r, "rules": rules})
    assert bad.status_code == 400 and "emergency rules cannot be disabled" in bad.json()["error"]["message"]
    fall["enabled"] = True
    next(x for x in rules if x["label"] == "cough")["channels"] = ["push"]
    good = client.put(f"{API}/houses/H-1042/alert-rules", headers=owner, json={**r, "rules": rules})
    assert good.status_code == 200 and good.json()["version"] == r["version"] + 1
    again = client.put(f"{API}/houses/H-1042/alert-rules", headers=owner, json={**r, "rules": rules})
    assert again.status_code == 409                            # someone saved in between

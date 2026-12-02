"""The alert monitor's (F3) and data service's (F4) screens in the dashboard: who may use which route
(paper Table 38 L4, L8-L11; Table 48 P17, P18), and the two kinds of alert link."""
from app.rules.landing_rule import menu_for

API = "/api/v1"


def _new_alert(client, atype="glass_break"):
    room = next(r["roomId"] for r in client.get("/stubs/f4/houses/H-1042/rooms").json()["items"] if r["type"] == "kitchen")
    return client.post("/stubs/f3/sim/alerts", json={"houseId": "H-1042", "roomId": room, "type": atype}).json()


def test_menus_show_the_new_screens_by_role():
    staff = [m["key"] for m in menu_for("staff")]
    assert {"ai", "simulator", "backups", "routine"} <= set(staff)
    assert "routine" in [m["key"] for m in menu_for("owner")]
    assert not {"ai", "simulator", "backups", "routine"} & {m["key"] for m in menu_for("device_team")}


def test_ai_models_are_staff_only(client, staff, owner, dev):
    assert client.get(f"{API}/ai/models", headers=owner).status_code == 403
    assert client.get(f"{API}/ai/models", headers=dev).status_code == 403
    r = client.get(f"{API}/ai/models", headers=staff)
    assert r.status_code == 200 and r.json()["items"][0]["state"]
    assert client.post(f"{API}/ai/models/M-B/deploy", headers=staff, json={"action": "deploy"}).status_code == 202
    assert client.post(f"{API}/ai/models/M-B/deploy", headers=staff, json={"action": "explode"}).status_code == 400
    assert client.post(f"{API}/ai/models", headers=staff, json={"tag": "bad tag!"}).status_code == 400


def test_staff_escalate_and_see_notifications(client, staff, owner):
    a = _new_alert(client)
    assert client.post(f"{API}/alerts/{a['alertId']}/escalate", headers=owner, json={"target": "family"}).status_code == 403
    r = client.post(f"{API}/alerts/{a['alertId']}/escalate", headers=staff, json={"target": "careCenter"})
    assert r.status_code == 202 and r.json()["alert"]["status"] == "escalated"
    notes = client.get(f"{API}/alerts/{a['alertId']}/notifications", headers=staff).json()["items"]
    assert notes and notes[0]["contact"] == "SafeNest Care Center"
    assert client.get(f"{API}/alerts/{a['alertId']}/notifications", headers=owner).status_code == 403   # L9: staff


def test_daily_routine_follows_the_house_scope(client, owner, owner2, dev, staff):
    r = client.get(f"{API}/houses/H-1042/patterns", headers=owner)
    assert r.status_code == 200 and len(r.json()["today"]) == 24
    assert client.get(f"{API}/houses/H-1042/patterns", headers=owner2).status_code == 403
    assert client.get(f"{API}/houses/H-1042/patterns", headers=dev).status_code == 403
    assert client.post(f"{API}/houses/H-1042/patterns/run", headers=staff).json() == {"created": []}


def test_simulator_is_staff_only(client, staff, owner):
    assert client.get(f"{API}/simulator/status", headers=owner).status_code == 403
    st = client.get(f"{API}/simulator/status", headers=staff).json()
    assert {"health", "features", "audit"} <= set(st)
    r = client.post(f"{API}/simulator/scenarios/glass", headers=staff)
    assert r.status_code == 200 and r.json()["alertId"]
    assert client.post(f"{API}/simulator/outage", headers=staff, json={"on": True}).json()["aiOutage"] is True
    client.post(f"{API}/simulator/outage", headers=staff, json={"on": False})


def test_backups_are_staff_only(client, staff, owner):
    assert client.get(f"{API}/db/backups", headers=owner).status_code == 403
    job = client.post(f"{API}/db/backups", headers=staff, json={"target": "postgres"})
    assert job.status_code == 202 and job.json()["jobId"]
    assert client.post(f"{API}/db/backups", headers=staff, json={"target": "oracle"}).status_code == 400
    assert any(j["jobId"] == job.json()["jobId"] for j in client.get(f"{API}/db/backups", headers=staff).json()["items"])
    assert client.post(f"{API}/db/restore", headers=staff, json={"target": "postgres"}).status_code == 202


def test_family_link_is_read_only_and_its_clip_plays(client, owner):
    a = _new_alert(client)
    url = client.post(f"{API}/alerts/{a['alertId']}/link", headers=owner).json()["url"]
    token = url.split("/a/", 1)[1]
    b = client.get(f"{API}/alert-link/{token}").json()
    assert b["readOnly"] is True and b["canAcknowledge"] is False
    assert b["clipUrl"].startswith(f"/api/v1/alerts/{a['alertId']}/clip?token=")
    assert client.get(b["clipUrl"]).status_code == 200
    assert client.post(f"{API}/alert-link/{token}/acknowledge").status_code == 403


def test_care_center_link_may_acknowledge_once(client):
    a = _new_alert(client)                                    # notified
    token = f"f3:{a['alertId']}:9999999999.stubsig"            # the stub does not check F3's token; F3 does
    b = client.get(f"{API}/alert-link/{token}").json()
    assert b["source"] == "care-center" and b["canAcknowledge"] is True and "houseId" not in b
    assert client.post(f"{API}/alert-link/{token}/acknowledge").json()["status"] == "acknowledged"
    assert client.post(f"{API}/alert-link/{token}/acknowledge").status_code == 409
    assert client.get(f"{API}/alert-link/f3:broken").status_code == 404

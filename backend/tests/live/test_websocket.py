"""WebSocket live channel tests (Table 10): auth first, topic scope, a new alert reaches the browser in
under one second with the right envelope, house.status follows, room profile pending -> applied,
resume after a gap, ping/pong."""
import json
import time

from tests.conftest import PW


def _token(client, email):
    return client.post("/api/v1/auth/login", json={"email": email, "password": PW}).json()["accessToken"]


def _recv_until(ws, kind, limit=20):
    for _ in range(limit):
        m = json.loads(ws.receive_text())
        if m["type"] == kind:
            return m
    raise AssertionError(f"no {kind}")


def _room(client, token, house, rtype):
    fp = client.get(f"/api/v1/houses/{house}/floorplan", headers={"authorization": "Bearer " + token}).json()
    return next(r for r in fp["rooms"] if r["type"] == rtype)["roomId"]


def test_auth_must_come_first(client):
    with client.websocket_connect("/ws/v1/live") as ws:
        ws.send_text(json.dumps({"type": "subscribe", "topics": ["houses:mine"]}))
        m = json.loads(ws.receive_text())
        assert m["type"] == "error" and m["data"]["code"] == "UNAUTHENTICATED"


def test_bad_token_rejected(client):
    with client.websocket_connect("/ws/v1/live") as ws:
        ws.send_text(json.dumps({"type": "auth", "token": "not-a-token"}))
        assert json.loads(ws.receive_text())["type"] == "error"


def test_new_alert_reaches_page_within_one_second(client):
    tok = _token(client, "james@example.com")
    with client.websocket_connect("/ws/v1/live") as ws:
        ws.send_text(json.dumps({"type": "auth", "token": tok}))
        assert json.loads(ws.receive_text())["type"] == "auth.ok"
        ws.send_text(json.dumps({"type": "subscribe", "topics": ["house:H-1043", "house:H-1001", "system"]}))
        sub = _recv_until(ws, "subscribed")
        assert sub["data"]["topics"] == ["house:H-1043"]          # not his house, not staff: filtered out
        room = _room(client, tok, "H-1043", "kitchen")
        t0 = time.perf_counter()
        client.post("/stubs/f3/sim/alerts", json={"houseId": "H-1043", "roomId": room, "type": "smoke_alarm"})
        m = _recv_until(ws, "alert.created")
        elapsed = time.perf_counter() - t0
        assert elapsed < 1.0, f"live delay {elapsed:.3f}s"
        assert set(m) == {"seq", "ts", "topic", "type", "data"} and m["topic"] == "house:H-1043"
        assert {"alertId", "houseId", "roomId", "type", "severity", "status"} <= set(m["data"])
        st = _recv_until(ws, "house.status")
        assert st["data"]["new"] == "red" and st["data"]["houseId"] == "H-1043" and "old" in st["data"]
        print(f"\n    live delay alert.created: {elapsed * 1000:.0f} ms")


def test_other_users_never_get_events_of_houses_they_may_not_see(client):
    maria = _token(client, "maria@example.com")
    with client.websocket_connect("/ws/v1/live") as ws:
        ws.send_text(json.dumps({"type": "auth", "token": maria}))
        json.loads(ws.receive_text())
        ws.send_text(json.dumps({"type": "subscribe", "topics": ["houses:mine"]}))
        _recv_until(ws, "subscribed")
        staff = _token(client, "staff@safenest.io")
        room = _room(client, staff, "H-1001", "kitchen")
        client.post("/stubs/f3/sim/alerts", json={"houseId": "H-1001", "roomId": room, "type": "glass_break"})
        room2 = _room(client, maria, "H-1042", "bedroom")
        client.post("/stubs/f3/sim/alerts", json={"houseId": "H-1042", "roomId": room2, "type": "cough"})
        m = _recv_until(ws, "alert.created")
        assert m["data"]["houseId"] == "H-1042"                   # the H-1001 event was never sent


def test_room_profile_pending_then_applied(client):
    tok = _token(client, "dev@safenest.io")
    h = {"authorization": "Bearer " + tok}
    room = _room(client, tok, "H-1042", "living")
    with client.websocket_connect("/ws/v1/live") as ws:
        ws.send_text(json.dumps({"type": "auth", "token": tok}))
        json.loads(ws.receive_text())
        ws.send_text(json.dumps({"type": "subscribe", "topics": ["house:H-1042"]}))
        _recv_until(ws, "subscribed")
        p = client.get(f"/api/v1/houses/H-1042/rooms/{room}/monitoring", headers=h).json()
        r = client.put(f"/api/v1/houses/H-1042/rooms/{room}/monitoring", headers=h,
                       json={"audio": {"enabled": True, "sensitivity": 2}, "camera": {"enabled": True}, "version": p["version"]})
        assert r.json()["applyState"] == "pending"
        for _ in range(40):
            m = _recv_until(ws, "device.state", 40)
            if m["data"].get("roomId") == room and m["data"].get("applyState") == "applied":
                break
        assert m["data"]["applyState"] == "applied" and m["data"]["appliedVersion"] == p["version"] + 1
    time.sleep(0.2)
    assert client.get(f"/api/v1/houses/H-1042/rooms/{room}/monitoring", headers=h).json()["applyState"] == "applied"


def test_resume_replays_missed_events_and_ping(client):
    tok = _token(client, "james@example.com")
    room = _room(client, tok, "H-1043", "bedroom")
    with client.websocket_connect("/ws/v1/live") as ws:
        ws.send_text(json.dumps({"type": "auth", "token": tok}))
        json.loads(ws.receive_text())
        ws.send_text(json.dumps({"type": "subscribe", "topics": ["house:H-1043"]}))
        _recv_until(ws, "subscribed")
        client.post("/stubs/f3/sim/alerts", json={"houseId": "H-1043", "roomId": room, "type": "cough"})
        first = _recv_until(ws, "alert.created")
    # the browser was away; two more events happen
    client.post("/stubs/f3/sim/alerts", json={"houseId": "H-1043", "roomId": room, "type": "cough"})
    client.post("/stubs/f3/sim/alerts", json={"houseId": "H-1043", "roomId": room, "type": "tv_loud"})
    time.sleep(0.3)
    with client.websocket_connect("/ws/v1/live") as ws:
        ws.send_text(json.dumps({"type": "auth", "token": tok}))
        json.loads(ws.receive_text())
        ws.send_text(json.dumps({"type": "resume", "lastSeq": {"house:H-1043": first["seq"]}}))
        got = []
        for _ in range(10):
            m = json.loads(ws.receive_text())
            if m["type"] == "resumed":
                break
            got.append(m)
        assert [m["type"] for m in got].count("alert.created") == 2
        assert all(m["seq"] > first["seq"] for m in got)
        ws.send_text(json.dumps({"type": "ping"}))
        assert _recv_until(ws, "pong")["type"] == "pong"


def test_report_ready_event(client):
    tok = _token(client, "maria@example.com")
    with client.websocket_connect("/ws/v1/live") as ws:
        ws.send_text(json.dumps({"type": "auth", "token": tok}))
        json.loads(ws.receive_text())
        ws.send_text(json.dumps({"type": "subscribe", "topics": ["reports:me"]}))
        _recv_until(ws, "subscribed")
        job = client.post("/api/v1/reports", headers={"authorization": "Bearer " + tok},
                          json={"type": "daily", "houseId": "H-1042", "from": "2026-11-01", "to": "2026-11-01", "format": "pdf"}).json()
        m = _recv_until(ws, "report.ready", 40)
        assert m["data"]["jobId"] == job["jobId"] and m["data"]["status"] == "ready"

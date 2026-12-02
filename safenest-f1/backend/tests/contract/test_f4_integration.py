"""Integration with the real data service (F4, paper section V): service tokens and the field adapters.

F4's original endpoints answer in snake_case; the endpoints added for the dashboard and the stub use camelCase.
The gateway must give the dashboard the same records either way. Live checks of every F4-backed function run
against the Docker stack (see TRACEABILITY.md, "Integration with the real data service").
"""
import jwt

from app.config import settings
from app.gateways.actor import current_actor, service_token
from app.gateways.neighbors import camel_keys, f4_audit, f4_event, f4_house
from app.rules.access_policy import User


def _claims(audience):
    return jwt.decode(service_token(audience), settings.jwt_secret, algorithms=["HS256"], audience=audience)


def test_background_calls_to_f4_use_staff_scope_as_user_0():
    c = _claims("f4")                                     # Table 53 has no service role; audit needs a number
    assert (c["sub"], c["role"], c["houses"]) == ("0", "staff", [])
    assert _claims("f3")["role"] == "service"


def test_user_calls_to_f4_carry_the_users_scope():
    tok = current_actor.set(User(id="78", name="James Hughes", email="james@example.com", role="owner",
                                 house_ids=["H-1043", "H-1044"]))
    try:
        c = _claims("f4")
    finally:
        current_actor.reset(tok)
    assert (c["sub"], c["role"], c["houses"], c["aud"]) == ("78", "owner", ["H-1043", "H-1044"], "f4")


def test_snake_case_house_becomes_the_dashboards_house():
    h = f4_house({"house_id": "H-1042", "name": "Lopez home", "owner_id": 77, "owner_email": "maria@example.com",
                  "address_line": "120 S 10th St", "city": "San Jose", "state": "CA", "status": "active",
                  "lat": 37.3, "lng": -121.9, "version": 3})
    assert (h["houseId"], h["ownerId"], h["ownerEmail"], h["lifecycle"]) == ("H-1042", "77", "maria@example.com",
                                                                            "active")
    assert h["address"] == "120 S 10th St, San Jose, CA" and h["residents"] == []
    closed = f4_house({"house_id": "H-1", "status": "closed", "address_line": "x", "city": "y", "state": "CA"})
    assert closed["lifecycle"] == "closed"


def test_camel_case_records_pass_unchanged():
    stub = {"houseId": "H-1", "addressLine": "x", "lifecycle": "active", "address": "x", "_id": "k"}
    assert camel_keys(stub) == stub
    assert f4_house(stub)["address"] == "x"


def test_events_and_audit_rows_from_f4():
    e = f4_event({"event_id": "seed-A-1", "house_id": "H-1042", "room_id": "R-2", "label": "glass_break",
                  "severity": "emergency", "ts": "2026-11-30T10:00:00"})
    assert e == {"houseId": "H-1042", "roomId": "R-2", "type": "glass_break", "severity": "emergency",
                 "time": "2026-11-30T10:00:00Z"}
    already = {"houseId": "H-1", "roomId": "R", "type": "cough", "severity": "info", "time": "t"}
    assert f4_event(already) == already
    a = f4_audit({"log_id": 9, "user_id": 77, "action": "login", "entity": "maria@example.com",
                  "details": '"from the dashboard"', "created_at": "2026-12-01T10:00:00+00:00"})
    assert a == {"ts": "2026-12-01T10:00:00+00:00", "userId": "77", "action": "login",
                 "target": "maria@example.com", "detail": "from the dashboard"}
    assert f4_audit({"log_id": 1, "user_id": None, "action": "x", "details": '{"reason": "r"}'})["detail"] == \
        '{"reason": "r"}'

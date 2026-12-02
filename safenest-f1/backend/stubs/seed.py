"""Seed realistic data into the neighbor stubs: ~120 homes in San Jose, rooms, devices, contacts,
subscriptions, 30 days of alert history and demo users for every role.

Run: python -m stubs.seed [--reset]       (make seed)
Demo users (password SafeNest2026! for all):
  maria@example.com    owner, 1 home  (H-1042 Lopez home)  -> lands on Owner home
  james@example.com    owner, 2 homes                      -> lands on own map
  newowner@example.com owner, 0 homes                      -> lands on Add home
  dev@safenest.io      device team, 24 assigned homes      -> lands on City map
  staff@safenest.io    cloud service staff, all homes      -> lands on Operations
"""
import json
import os
import random
import sys
from datetime import datetime, timedelta, timezone

import bcrypt
from sqlalchemy import func, insert, select

from stubs import db

PASSWORD = "SafeNest2026!"
N_HOUSES = 120
CENTER = (37.3290, -121.8880)

STREETS = ["S 10th St", "N 1st St", "The Alameda", "E Santa Clara St", "W San Carlos St", "Lincoln Ave",
           "Story Rd", "Almaden Expy", "Blossom Hill Rd", "Tully Rd", "Berryessa Rd", "Meridian Ave",
           "Camden Ave", "Capitol Expy", "Stevens Creek Blvd", "Willow St", "Bascom Ave", "Park Ave",
           "Hedding St", "Taylor St", "Julian St", "Bird Ave", "Curtner Ave", "Hillsdale Ave"]
ZIPS = ["95112", "95110", "95126", "95116", "95125", "95128", "95122", "95136", "95123", "95111", "95131", "95118"]
SURNAMES = ["Lopez", "Nguyen", "Patel", "Garcia", "Kim", "Chen", "Singh", "Martinez", "Tran", "Johnson", "Silva",
            "Okafor", "Rossi", "Kowalski", "Haddad", "Yamamoto", "Murphy", "Ali", "Ramirez", "Cohen", "Novak",
            "Dubois", "Petrov", "Larsen", "Reyes", "Hughes", "Fischer", "Moreau", "Sato", "Ibrahim"]
FIRST = ["Rosa", "Ana", "Wei", "Priya", "Tomas", "Mei", "Raj", "Lucia", "Hung", "Grace", "Paulo", "Ngozi",
         "Marco", "Ewa", "Omar", "Yuki", "Sean", "Aisha", "Carlos", "Dana"]

ROOM_TEMPLATE = [
    ("Living room", "living", 0.00, 0.00, 0.42, 0.55),
    ("Kitchen", "kitchen", 0.42, 0.00, 0.33, 0.40),
    ("Hall", "hall", 0.42, 0.40, 0.33, 0.15),
    ("Bathroom", "bathroom", 0.75, 0.00, 0.25, 0.30),
    ("Garage", "garage", 0.75, 0.30, 0.25, 0.25),
    ("Bedroom", "bedroom", 0.00, 0.55, 0.40, 0.45),
    ("Main bedroom", "bedroom", 0.40, 0.55, 0.35, 0.45),
    ("Bathroom 2", "bathroom", 0.75, 0.55, 0.25, 0.45),
]
ROOM_DEVICES = {
    "living": [("camera", "Living camera"), ("motion", "Motion sensor")],
    "kitchen": [("microphone", "Kitchen mic"), ("smoke_detector", "Smoke detector")],
    "hall": [("camera", "Hall camera"), ("door_sensor", "Front door")],
    "bathroom": [("water_leak", "Leak sensor"), ("microphone", "Bathroom mic")],
    "bedroom": [("motion", "Bed motion"), ("microphone", "Bedroom mic")],
    "garage": [("door_sensor", "Garage door")],
}
ROOM_ALERTS = {
    "living": ["fall", "tv_loud", "cough", "no_motion"], "kitchen": ["smoke_alarm", "stove_on", "glass_break", "cough"],
    "hall": ["door_forced", "door", "unknown_voice"], "bathroom": ["fall", "water_leak", "cough"],
    "bedroom": ["cough", "scream", "no_motion"], "garage": ["door", "door_forced", "window_open"],
}
SEVERITY = {"glass_break": "emergency", "fall": "emergency", "smoke_alarm": "emergency", "scream": "emergency",
            "door_forced": "security", "window_open": "security", "unknown_voice": "security",
            "water_leak": "safety", "no_motion": "safety", "stove_on": "safety",
            "cough": "info", "door": "info", "tv_loud": "info"}


def iso(t: datetime) -> str:
    return t.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def seed(reset: bool = False):
    rnd = random.Random(281)
    if reset:
        db.drop_all()
    db.create_all()
    now = datetime.now(timezone.utc)
    pw = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=10)).decode()
    houses, rooms, devices, contacts, subs, alerts = [], [], [], [], [], []
    room_no, dev_no, alert_no = 10, 2200, 88000

    # pick the special houses: red (open emergency), yellow (open warning / device offline), gray (no devices)
    ids = [f"H-{1000 + i}" for i in range(1, N_HOUSES + 1)]
    others = [h for h in ids if h not in ("H-1042", "H-1043", "H-1044")]
    rnd.shuffle(others)
    red = set(others[:3]) | {"H-1044"}
    yellow_alert = set(others[3:8])
    yellow_offline = set(others[8:11]) | {"H-1043"}
    gray = set(others[11:13])

    for i, hid in enumerate(ids):
        sur = SURNAMES[i % len(SURNAMES)]
        if hid == "H-1042":
            name, addr, zp, lat, lng = "Lopez home", "120 S 10th St", "95112", 37.3361, -121.8800
        else:
            name = f"{sur} home" if i < len(SURNAMES) else f"{sur} home {i // len(SURNAMES) + 1}"
            addr = f"{rnd.randint(100, 4999)} {rnd.choice(STREETS)}"
            zp = rnd.choice(ZIPS)
            lat = round(CENTER[0] + rnd.gauss(0, 0.035), 6)
            lng = round(CENTER[1] + rnd.gauss(0, 0.045), 6)
        residents = [{"name": f"{rnd.choice(FIRST)} {sur}", "age": rnd.randint(68, 94), "notes": rnd.choice(["", "uses a walker", "hearing aid", "diabetic"])}]
        houses.append(dict(house_id=hid, name=name, owner_id=None, owner_email=None, address_line=addr, city="San Jose",
                           state="CA", zip=zp, lat=lat, lng=lng, timezone="America/Los_Angeles", residents=residents,
                           status="active", version=1, created_at=iso(now - timedelta(days=rnd.randint(60, 400)))))
        contacts.append(dict(house_id=hid, name=f"{rnd.choice(FIRST)} {sur}", type="emergency",
                             phone=f"+1 408 555 {rnd.randint(1000, 9999)}", email=f"family.{sur.lower()}@example.com", priority=1))
        contacts.append(dict(house_id=hid, name="Dr. " + rnd.choice(SURNAMES), type="doctor",
                             phone=f"+1 408 555 {rnd.randint(1000, 9999)}", email="", priority=2))
        start = (now - timedelta(days=rnd.randint(30, 300))).date().isoformat()
        subs.append(dict(sub_id=f"S-{hid[2:]}A", house_id=hid, service_type="audio", plan="standard", status="active", start=start, end=None))
        if rnd.random() < 0.8 or hid == "H-1042":
            subs.append(dict(sub_id=f"S-{hid[2:]}V", house_id=hid, service_type="video", plan="premium" if rnd.random() < 0.3 else "standard",
                             status="active", start=start, end=None))
        if rnd.random() < 0.3:
            subs.append(dict(sub_id=f"S-{hid[2:]}P", house_id=hid, service_type="pattern", plan="basic", status="active", start=start, end=None))

        house_rooms = []
        for (rname, rtype, x, y, w, h) in ROOM_TEMPLATE:
            room_no += 1
            rid = f"R-{room_no}"
            audio = rtype in ("kitchen", "bathroom", "bedroom", "living")
            camera = rtype in ("hall", "living")
            rooms.append(dict(room_id=rid, house_id=hid, name=rname, type=rtype, floor=1, x=x, y=y, w=w, h=h,
                              audio_on=audio, camera_on=camera, sensitivity=3,
                              schedule=[{"days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"], "from": "00:00", "to": "23:59"}],
                              version=1, apply_state="applied"))
            house_rooms.append((rid, rtype, x, y, w, h))
            if hid in gray:
                continue
            for k, (dtype, dname) in enumerate(ROOM_DEVICES[rtype]):
                dev_no += 1
                did = f"D-{dev_no}"
                state, offline_since = "online", None
                if hid in yellow_offline and k == 0 and rtype == "hall":
                    state, offline_since = "offline", iso(now - timedelta(minutes=rnd.randint(25, 300)))
                elif rnd.random() < 0.02:
                    state = "degraded"
                devices.append(dict(device_id=did, house_id=hid, room_id=rid, type=dtype, name=dname, state=state,
                                    signal_dbm=rnd.randint(-72, -42) if state != "degraded" else -86,
                                    last_seen=iso(now - timedelta(seconds=rnd.randint(5, 90))) if state != "offline" else offline_since,
                                    offline_since=offline_since,
                                    pos_x=round(x + w * (0.3 + 0.4 * k), 3), pos_y=round(y + h * 0.5, 3),
                                    firmware=rnd.choice(["1.4.2", "1.4.2", "1.5.0", "1.3.9"]), config={},
                                    applied_version=1, apply_state="applied"))

        # 30 days of closed alert history
        rate = 2.2 if hid == "H-1042" else rnd.uniform(0.2, 1.2)
        for d in range(30, -1, -1):
            for _ in range(int(rnd.expovariate(1 / rate)) if rate else 0):
                rid, rtype, *_ = rnd.choice(house_rooms)
                atype = rnd.choice(ROOM_ALERTS[rtype])
                if rnd.random() < 0.55:
                    atype = "cough" if rtype != "garage" else "door"
                t = now - timedelta(days=d, hours=rnd.randint(0, 23), minutes=rnd.randint(0, 59))
                if t > now - timedelta(minutes=20):
                    continue
                alert_no += rnd.randint(1, 7)
                status = rnd.choices(["resolved", "false_alarm", "acknowledged"], [0.8, 0.15, 0.05])[0]
                if status == "acknowledged" and SEVERITY[atype] in ("emergency", "security", "safety"):
                    status = "resolved"
                alerts.append(dict(alert_id=f"A-{alert_no}", house_id=hid, room_id=rid, type=atype, severity=SEVERITY[atype],
                                   status=status, time=iso(t), confidence=round(rnd.uniform(0.72, 0.99), 2),
                                   acknowledged_by="Rosa Lopez" if hid == "H-1042" else "family",
                                   resolved_at=iso(t + timedelta(minutes=rnd.randint(2, 50))) if status != "acknowledged" else None,
                                   updated_by="family"))
        # open alerts that make the color
        if hid in red or hid in yellow_alert:
            if hid in red:
                atype = rnd.choice(["glass_break", "fall", "smoke_alarm"])
            else:
                atype = rnd.choice(["water_leak", "door_forced", "no_motion", "window_open"])
            target = {"glass_break": "kitchen", "fall": "bathroom", "smoke_alarm": "kitchen", "water_leak": "bathroom",
                      "door_forced": "hall", "no_motion": "living", "window_open": "garage"}[atype]
            rid = next(r[0] for r in house_rooms if r[1] == target)
            alert_no += 3
            alerts.append(dict(alert_id=f"A-{alert_no}", house_id=hid, room_id=rid, type=atype, severity=SEVERITY[atype],
                               status=rnd.choice(["notified", "acknowledged"]) if hid != "H-1044" else "notified",
                               time=iso(now - timedelta(minutes=rnd.randint(4, 90))), confidence=0.93,
                               acknowledged_by=None, resolved_at=None, updated_by=None))

    users = [
        dict(user_id="U-77", name="Maria Lopez", email="maria@example.com", role="owner", pw_hash=pw, house_ids=["H-1042"]),
        dict(user_id="U-78", name="James Hughes", email="james@example.com", role="owner", pw_hash=pw, house_ids=["H-1043", "H-1044"]),
        dict(user_id="U-79", name="Nora New", email="newowner@example.com", role="owner", pw_hash=pw, house_ids=[]),
        dict(user_id="U-20", name="Dev Patel", email="dev@safenest.io", role="device_team", pw_hash=pw,
             house_ids=["H-1042", "H-1043", "H-1044"] + [h for h in ids[:40] if h not in ("H-1042", "H-1043", "H-1044")][:21]),
        dict(user_id="U-10", name="Sam Staff", email="staff@safenest.io", role="staff", pw_hash=pw, house_ids=[]),
    ]
    for h in houses:
        if h["house_id"] == "H-1042":
            h["owner_id"], h["owner_email"] = "U-77", "maria@example.com"
        elif h["house_id"] in ("H-1043", "H-1044"):
            h["owner_id"], h["owner_email"] = "U-78", "james@example.com"
            h["name"] = "Hughes home" if h["house_id"] == "H-1043" else "Hughes cottage"

    with db.engine.begin() as c:
        c.execute(insert(db.users), users)
        c.execute(insert(db.houses), houses)
        c.execute(insert(db.rooms), rooms)
        c.execute(insert(db.devices), devices)
        c.execute(insert(db.contacts), contacts)
        c.execute(insert(db.subscriptions), subs)
        for i in range(0, len(alerts), 1000):
            c.execute(insert(db.alerts), alerts[i:i + 1000])
    export_platform_seed(houses, rooms, devices, contacts, alerts, users=users, subs=subs)
    return {"houses": len(houses), "rooms": len(rooms), "devices": len(devices), "alerts": len(alerts), "users": len(users)}


def export_platform_seed(houses, rooms, devices, contacts, alerts, users=(), subs=()):
    """Write the same homes for the real alert monitor (F3) and data service (F4), so all components share users,
    houses, rooms, devices, contacts, subscriptions and the alert history. Only when PLATFORM_SEED_FILE is set
    (Docker: a shared volume). F4 keeps numeric user ids, so "U-77" is exported as 77."""
    path = os.environ.get("PLATFORM_SEED_FILE")
    if not path:
        return
    data = {
        "users": [{"userId": int(u["user_id"].split("-")[1]), "name": u["name"], "email": u["email"],
                   "role": u["role"], "pwHash": u["pw_hash"],
                   "assignedHouseIds": u["house_ids"] if u["role"] == "device_team" else []} for u in users],
        "houses": [{"houseId": h["house_id"], "name": h["name"], "timezone": h.get("timezone", "America/Los_Angeles"),
                    "ownerEmail": h.get("owner_email"), "addressLine": h["address_line"], "city": h["city"],
                    "state": h["state"], "zip": h["zip"], "lat": h["lat"], "lng": h["lng"],
                    "residents": h.get("residents") or [], "status": h.get("status", "active")} for h in houses],
        "rooms": [{"roomId": r["room_id"], "houseId": r["house_id"], "name": r["name"], "type": r["type"],
                   "floor": r.get("floor", 1), "x": r["x"], "y": r["y"], "w": r["w"], "h": r["h"],
                   "audioOn": r.get("audio_on", False), "cameraOn": r.get("camera_on", False),
                   "sensitivity": r.get("sensitivity", 3), "schedule": r.get("schedule") or [],
                   "applyState": r.get("apply_state", "applied")} for r in rooms],
        "subscriptions": [{"subId": x["sub_id"], "houseId": x["house_id"], "serviceType": x["service_type"],
                           "plan": x["plan"], "status": x["status"], "start": x.get("start"), "end": x.get("end")}
                          for x in subs],
        "devices": [{"deviceId": d["device_id"], "houseId": d["house_id"], "roomId": d["room_id"], "type": d["type"],
                     "state": d["state"], "lastSeen": d.get("last_seen"), "name": d.get("name"),
                     "signalDbm": d.get("signal_dbm"), "offlineSince": d.get("offline_since"),
                     "x": d.get("pos_x"), "y": d.get("pos_y"), "firmware": d.get("firmware")} for d in devices],
        "contacts": [{"houseId": c["house_id"], "name": c["name"], "type": c.get("type", "family"),
                      "phone": c.get("phone", ""),
                      "email": c.get("email", ""), "priority": c.get("priority", 9)} for c in contacts],
        "alerts": [{"alertId": a["alert_id"], "houseId": a["house_id"], "roomId": a["room_id"], "type": a["type"],
                    "severity": a["severity"], "status": a["status"], "createdAt": a["time"],
                    "updatedAt": a.get("resolved_at") or a["time"], "confidence": a.get("confidence"),
                    "ackBy": a.get("acknowledged_by")} for a in alerts],
    }
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def seed_if_empty():
    db.create_all()
    with db.engine.begin() as c:
        n = c.execute(select(func.count()).select_from(db.houses)).scalar()
    if not n:
        return seed()
    return None


if __name__ == "__main__":
    out = seed(reset="--reset" in sys.argv)
    print("seeded:", out)
    print("demo users (password SafeNest2026!): maria@example.com, james@example.com, newowner@example.com, "
          "dev@safenest.io, staff@safenest.io")

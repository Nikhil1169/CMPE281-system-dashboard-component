"""Load the SafeNest platform seed into the data service (F4).

The dashboard's seed (F1, `make seed`) writes one JSON file with the demo users, houses, rooms, contacts,
subscriptions and 30 days of alert history; the alert monitor (F3) loads the same file. Here:
  - PostgreSQL: users, houses, device-team assignments, rooms, contacts, subscriptions (tables of 001 + 002)
  - MongoDB sensor_events: one event per historical alert (P10), so charts and billing have activity
It replaces the previous demo data. It connects as the migration role (`safenest`), which RLS does not apply to,
because a seed must write every tenant's rows.

  python -m app.platform_seed /seed/platform_seed.json
"""
import asyncio
import json
import os
import sys
from datetime import datetime, timezone

import asyncpg
from pymongo import MongoClient

PG = os.environ.get("SEED_PG_DSN", "postgresql://safenest:safenest@postgres:5432/safenest")
MONGO = os.environ.get("MONGO_URI", "mongodb://mongo:27017")

TABLES = ("dashboard_prefs, report_jobs, subscriptions, contacts, house_assignments, rooms, devices, "
          "alert_event_receipts, alerts, audit_logs, houses, users")


def _utc(v: str | None) -> datetime | None:
    if not v:
        return None
    t = datetime.fromisoformat(v.replace("Z", "+00:00"))
    return t.astimezone(timezone.utc).replace(tzinfo=None) if t.tzinfo else t


def _day(v: str | None):
    return datetime.fromisoformat(v[:10]).date() if v else None


async def load_pg(data: dict) -> dict:
    c = await asyncpg.connect(PG)
    try:
        async with c.transaction():
            await c.execute(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE")
            await c.executemany(
                "INSERT INTO users(user_id,email,password_hash,role,name) VALUES($1,$2,$3,$4,$5)",
                [(u["userId"], u["email"].lower(), u["pwHash"], u["role"], u["name"]) for u in data["users"]])
            await c.execute("SELECT setval('users_user_id_seq', (SELECT max(user_id) FROM users))")
            by_email = {u["email"].lower(): u["userId"] for u in data["users"]}
            await c.executemany(
                "INSERT INTO houses(house_id,owner_id,name,address_line,city,state,zip,lat,lng,timezone,residents,status) "
                "VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)",
                [(h["houseId"], by_email.get((h.get("ownerEmail") or "").lower()), h["name"], h["addressLine"],
                  h["city"], h["state"], h["zip"], h["lat"], h["lng"], h["timezone"], json.dumps(h["residents"]),
                  h["status"]) for h in data["houses"]])
            await c.executemany(
                "INSERT INTO house_assignments(user_id,house_id) VALUES($1,$2)",
                [(u["userId"], hid) for u in data["users"] for hid in u.get("assignedHouseIds", [])])
            await c.executemany(
                "INSERT INTO rooms(room_id,house_id,name,type,floor,x,y,w,h,audio_on,camera_on,sensitivity,schedule,"
                "apply_state) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)",
                [(r["roomId"], r["houseId"], r["name"], r["type"], r["floor"], r["x"], r["y"], r["w"], r["h"],
                  r["audioOn"], r["cameraOn"], r["sensitivity"], json.dumps(r["schedule"]), r["applyState"])
                 for r in data["rooms"]])
            await c.executemany(
                "INSERT INTO contacts(house_id,name,type,phone,email,priority) VALUES($1,$2,$3,$4,$5,$6)",
                [(x["houseId"], x["name"], x["type"], x["phone"], x["email"], x["priority"]) for x in data["contacts"]])
            await c.executemany(
                "INSERT INTO subscriptions(sub_id,house_id,service_type,plan,status,start_date,end_date) "
                "VALUES($1,$2,$3,$4,$5,$6,$7)",
                [(s["subId"], s["houseId"], s["serviceType"], s["plan"], s["status"], _day(s.get("start")),
                  _day(s.get("end"))) for s in data["subscriptions"]])
            # devices for the device manager (F2), which keeps its records here (migration 003)
            await c.executemany(
                "INSERT INTO devices(device_id,house_id,room_id,type,name,status,signal_dbm,last_seen,offline_since,"
                "pos_x,pos_y,firmware,serial,model,mqtt_username,config_version,applied_version,apply_state) "
                "VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,1,1,'applied')",
                [(d["deviceId"], d["houseId"], d["roomId"], d["type"], d.get("name") or d["type"], d["state"],
                  d.get("signalDbm"), _utc(d.get("lastSeen")), _utc(d.get("offlineSince")), d.get("x"), d.get("y"),
                  d.get("firmware"), f"SN-{d['deviceId']}", f"SN-{d['type'][:4].title()}-1", d["deviceId"])
                 for d in data.get("devices", [])])
        return {t: await c.fetchval(f"SELECT count(*) FROM {t}") for t in ("users", "houses", "rooms", "contacts",
                                                                             "subscriptions", "house_assignments",
                                                                             "devices")}
    finally:
        await c.close()


def load_mongo(data: dict) -> int:
    db = MongoClient(MONGO)["safenest"]
    db["sensor_events"].delete_many({})
    db["stats_rollups"].delete_many({})
    db["sensor_events"].create_index("event_id", unique=True)
    db["sensor_events"].create_index([("house_id", 1), ("ts", -1)])
    docs = [{"event_id": f"seed-{a['alertId']}", "house_id": a["houseId"], "device_id": None,
             "room_id": a["roomId"], "label": a["type"], "severity": a["severity"],
             "confidence": a.get("confidence"), "clip_ref": None, "alert_id": a["alertId"],
             "ts": _utc(a["createdAt"])} for a in data.get("alerts", [])]
    if docs:
        db["sensor_events"].insert_many(docs)
    return len(docs)


def main(path: str):
    with open(path) as f:
        data = json.load(f)
    counts = asyncio.run(load_pg(data))
    counts["sensor_events"] = load_mongo(data)
    print("platform seed loaded:", counts)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/seed/platform_seed.json")

"""Database of the neighbor STUBS (F2 device manager, F3 alert monitor, F4 data management).

These tables stand in for the teammates' components. The dashboard (F1) never touches them
directly; it only calls the stub REST APIs. PostgreSQL via DATABASE_URL, SQLite fallback.
Physical names are snake_case; the APIs expose camelCase (paper Table 6).
"""
import os

from sqlalchemy import (JSON, Boolean, Column, Float, Integer, MetaData, String, Table, Text,
                        create_engine)

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./data/safenest.db")
if DATABASE_URL.startswith("sqlite"):
    os.makedirs("./data", exist_ok=True)

engine = create_engine(DATABASE_URL, future=True, pool_pre_ping=True,
                       connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
md = MetaData()

# ---------- F4 data management ----------
users = Table("users", md,
              Column("user_id", String, primary_key=True), Column("name", String), Column("email", String, unique=True),
              Column("role", String), Column("pw_hash", String), Column("house_ids", JSON, default=list))

houses = Table("houses", md,
               Column("house_id", String, primary_key=True), Column("name", String), Column("owner_id", String),
               Column("owner_email", String), Column("address_line", String), Column("city", String),
               Column("state", String), Column("zip", String), Column("lat", Float), Column("lng", Float),
               Column("timezone", String), Column("residents", JSON, default=list),
               Column("status", String, default="active"),  # active | closed (lifecycle; color is computed by F1)
               Column("close_reason", String, nullable=True), Column("version", Integer, default=1),
               Column("created_at", String))

rooms = Table("rooms", md,
              Column("room_id", String, primary_key=True), Column("house_id", String, index=True),
              Column("name", String), Column("type", String), Column("floor", Integer, default=1),
              Column("x", Float), Column("y", Float), Column("w", Float), Column("h", Float),
              Column("audio_on", Boolean, default=False), Column("camera_on", Boolean, default=False),
              Column("sensitivity", Integer, default=3), Column("schedule", JSON, default=list),
              Column("version", Integer, default=1), Column("apply_state", String, default="applied"))

contacts = Table("contacts", md,
                 Column("id", Integer, primary_key=True, autoincrement=True), Column("house_id", String, index=True),
                 Column("name", String), Column("type", String), Column("phone", String), Column("email", String),
                 Column("priority", Integer))

subscriptions = Table("subscriptions", md,
                      Column("sub_id", String, primary_key=True), Column("house_id", String, index=True),
                      Column("service_type", String), Column("plan", String), Column("status", String),
                      Column("start", String), Column("end", String, nullable=True))

report_jobs = Table("report_jobs", md,
                    Column("job_id", String, primary_key=True), Column("user_id", String, index=True),
                    Column("house_id", String), Column("type", String), Column("from_date", String),
                    Column("to_date", String), Column("format", String), Column("status", String),
                    Column("progress", Integer, default=0), Column("file_key", String, nullable=True),
                    Column("created_at", String))

dashboard_prefs = Table("dashboard_prefs", md,
                        Column("user_id", String, primary_key=True), Column("theme", String, default="light"),
                        Column("default_house", String, nullable=True), Column("default_period", String, default="week"),
                        Column("notify", JSON, default=dict))

audit_logs = Table("audit_logs", md,
                   Column("id", Integer, primary_key=True, autoincrement=True), Column("ts", String),
                   Column("user_id", String, nullable=True), Column("action", String), Column("target", String, nullable=True),
                   Column("detail", Text, nullable=True))

# Paper 3.8.3 stores rollups in MongoDB. Agreed change: the F4 stub keeps them in PostgreSQL,
# with the same document shape in a JSON column, so the API answer is identical.
stats_rollups = Table("stats_rollups", md,
                      Column("id", String, primary_key=True),  # "H-1042:2026-11-01T03"
                      Column("house_id", String, index=True), Column("step", String),
                      Column("start", String, index=True), Column("doc", JSON))

# ---------- F2 device manager ----------
devices = Table("devices", md,
                Column("device_id", String, primary_key=True), Column("house_id", String, index=True),
                Column("room_id", String), Column("type", String), Column("name", String),
                Column("state", String), Column("signal_dbm", Integer), Column("last_seen", String),
                Column("offline_since", String, nullable=True), Column("pos_x", Float), Column("pos_y", Float),
                Column("firmware", String), Column("config", JSON, default=dict),
                Column("applied_version", Integer, default=0), Column("apply_state", String, default="applied"))

# ---------- F3 alert monitor ----------
alerts = Table("alerts", md,
               Column("alert_id", String, primary_key=True), Column("house_id", String, index=True),
               Column("room_id", String), Column("type", String), Column("severity", String),
               Column("status", String, index=True), Column("time", String, index=True),
               Column("confidence", Float), Column("acknowledged_by", String, nullable=True),
               Column("resolved_at", String, nullable=True), Column("updated_by", String, nullable=True),
               Column("version", Integer, default=1))

alert_rules = Table("alert_rules", md,
                    Column("house_id", String, primary_key=True), Column("rules", JSON))


def create_all():
    md.create_all(engine)


def drop_all():
    md.drop_all(engine)

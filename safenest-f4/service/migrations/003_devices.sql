-- 003: data of the device manager (F2), which keeps its records here (paper section III, Table 30:
-- device records, config versions, command results through the data service). Idempotent, like 002.
-- Telemetry goes to MongoDB (device_telemetry, TTL 14 days), not to PostgreSQL.

ALTER TABLE devices ADD COLUMN IF NOT EXISTS name TEXT;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS signal_dbm INT;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS battery INT;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS offline_since TIMESTAMPTZ;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS config JSONB DEFAULT '{}'::jsonb;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS config_version INT DEFAULT 0;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS applied_version INT DEFAULT 0;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS apply_state TEXT DEFAULT 'applied';
ALTER TABLE devices ADD COLUMN IF NOT EXISTS mqtt_username TEXT;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS key_hash TEXT;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS target_firmware TEXT;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS closed_reason TEXT;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT now();
-- positions are fractions of the floor plan (0..1), like rooms
ALTER TABLE devices ALTER COLUMN pos_x TYPE REAL;
ALTER TABLE devices ALTER COLUMN pos_y TYPE REAL;
CREATE INDEX IF NOT EXISTS devices_house_idx ON devices(house_id);

-- V6-V8: every configuration is a numbered version; Applied only after the device's /ack
CREATE TABLE IF NOT EXISTS device_configs (
  device_id TEXT NOT NULL REFERENCES devices(device_id) ON DELETE CASCADE,
  version INT NOT NULL,
  house_id TEXT NOT NULL,
  config JSONB NOT NULL,
  state TEXT NOT NULL DEFAULT 'pending',          -- pending | applied | failed | superseded
  created_by TEXT,
  created_at TIMESTAMPTZ DEFAULT now(),
  applied_at TIMESTAMPTZ,
  PRIMARY KEY (device_id, version)
);

-- V9-V10: commands and their results; a command expires after 10 minutes and never runs after that
CREATE TABLE IF NOT EXISTS device_commands (
  command_id TEXT PRIMARY KEY,
  device_id TEXT NOT NULL REFERENCES devices(device_id) ON DELETE CASCADE,
  house_id TEXT NOT NULL,
  cmd TEXT NOT NULL,
  args JSONB DEFAULT '{}'::jsonb,
  status TEXT NOT NULL DEFAULT 'sent',             -- sent | done | failed | expired
  result JSONB,
  created_by TEXT,
  created_at TIMESTAMPTZ DEFAULT now(),
  expires_at TIMESTAMPTZ NOT NULL,
  finished_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS device_commands_device_idx ON device_commands(device_id, created_at);

DO $$
DECLARE t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY['devices', 'device_configs', 'device_commands'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('DROP POLICY IF EXISTS %I ON %I', t || '_tenant', t);
    EXECUTE format('CREATE POLICY %I ON %I USING (app_is_staff() OR house_id = ANY(app_tenant_houses())) '
                   'WITH CHECK (app_is_staff() OR house_id = ANY(app_tenant_houses()))', t || '_tenant', t);
  END LOOP;
END
$$;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO safenest_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO safenest_app;

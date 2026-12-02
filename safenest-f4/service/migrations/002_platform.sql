-- SafeNest F4 schema, step 2: the tables and columns the dashboard (F1) needs from the data service.
-- Paper Table 48 (P1, P3, P4, P9, P14, P23) and Table 51. Idempotent, so `make seed` can re-apply it to an
-- existing database; on a new volume Postgres runs it after 001_init.sql.

ALTER TABLE users ADD COLUMN IF NOT EXISTS name TEXT;

ALTER TABLE houses ADD COLUMN IF NOT EXISTS residents JSONB DEFAULT '[]'::jsonb;
ALTER TABLE houses ADD COLUMN IF NOT EXISTS close_reason TEXT;

-- Floor-map layout is stored as fractions of the plan (0..1), so the box needs real numbers.
ALTER TABLE rooms ALTER COLUMN x TYPE DOUBLE PRECISION;
ALTER TABLE rooms ALTER COLUMN y TYPE DOUBLE PRECISION;
ALTER TABLE rooms ALTER COLUMN w TYPE DOUBLE PRECISION;
ALTER TABLE rooms ALTER COLUMN h TYPE DOUBLE PRECISION;
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS schedule JSONB DEFAULT '[]'::jsonb;
ALTER TABLE rooms ADD COLUMN IF NOT EXISTS apply_state TEXT DEFAULT 'applied';

-- Device-team assignments (their token's house list); owners' houses come from houses.owner_id.
CREATE TABLE IF NOT EXISTS house_assignments (
  user_id BIGINT REFERENCES users(user_id) ON DELETE CASCADE,
  house_id TEXT REFERENCES houses(house_id) ON DELETE CASCADE,
  PRIMARY KEY (user_id, house_id)
);

CREATE TABLE IF NOT EXISTS contacts (
  contact_id BIGSERIAL PRIMARY KEY,
  house_id TEXT NOT NULL REFERENCES houses(house_id) ON DELETE CASCADE,
  name TEXT NOT NULL, type TEXT NOT NULL, phone TEXT DEFAULT '', email TEXT DEFAULT '',
  priority INT DEFAULT 1
);
CREATE INDEX IF NOT EXISTS contacts_house_idx ON contacts(house_id, priority);

CREATE TABLE IF NOT EXISTS subscriptions (
  sub_id TEXT PRIMARY KEY,
  house_id TEXT NOT NULL REFERENCES houses(house_id) ON DELETE CASCADE,
  service_type TEXT NOT NULL, plan TEXT NOT NULL DEFAULT 'standard',
  status TEXT NOT NULL DEFAULT 'active', start_date DATE, end_date DATE
);
CREATE INDEX IF NOT EXISTS subscriptions_house_idx ON subscriptions(house_id);

CREATE TABLE IF NOT EXISTS report_jobs (
  job_id TEXT PRIMARY KEY,
  user_id BIGINT, house_id TEXT, type TEXT, from_date TEXT, to_date TEXT, format TEXT,
  status TEXT DEFAULT 'queued', progress INT DEFAULT 0, file_key TEXT,
  created_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS report_jobs_user_idx ON report_jobs(user_id, created_at);

CREATE TABLE IF NOT EXISTS dashboard_prefs (
  user_id BIGINT PRIMARY KEY,
  theme TEXT DEFAULT 'light', default_house TEXT, default_period TEXT DEFAULT 'week',
  notify JSONB DEFAULT '{}'::jsonb
);

-- Row-level security for the house-scoped tables, same rule as 001 (staff, or a house in the token list).
DO $$
DECLARE t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY['rooms', 'contacts', 'subscriptions'] LOOP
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

-- Core: companies, people, teams, agents. Plus the roles and the tenant check every later table uses.

CREATE EXTENSION IF NOT EXISTS vector;

-- app_user: what the application connects as. Not an owner, cannot bypass row-level security.
-- app_privacy: only for authorised "forget this" requests. Same tenant limits, but may delete.
-- migrate.py gives app_user its login password; passwords never go in migrations.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_user') THEN
    CREATE ROLE app_user NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_privacy') THEN
    CREATE ROLE app_privacy NOLOGIN;
  END IF;
END $$;

CREATE SCHEMA app;
GRANT USAGE ON SCHEMA app TO app_user, app_privacy;
GRANT USAGE ON SCHEMA public TO app_user, app_privacy;

-- Set per transaction: SELECT set_config('app.tenant_id', '<uuid>', true)
-- Not set -> NULL -> every policy is false -> no rows.
CREATE FUNCTION app.current_tenant() RETURNS uuid
LANGUAGE sql STABLE
AS $$ SELECT nullif(current_setting('app.tenant_id', true), '')::uuid $$;

-- Turns on tenant isolation for one table. Called for every table in every migration.
CREATE FUNCTION app.protect(tbl regclass, tenant_col name DEFAULT 'tenant_id') RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
  EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY', tbl);
  EXECUTE format('ALTER TABLE %s FORCE ROW LEVEL SECURITY', tbl);
  EXECUTE format(
    'CREATE POLICY tenant_isolation ON %s USING (%I = (SELECT app.current_tenant())) '
    'WITH CHECK (%I = (SELECT app.current_tenant()))', tbl, tenant_col, tenant_col);
END $$;
REVOKE EXECUTE ON FUNCTION app.protect(regclass, name) FROM PUBLIC;

CREATE TABLE tenants (
  id         uuid PRIMARY KEY DEFAULT uuidv7(),
  name       text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE users (
  tenant_id  uuid NOT NULL REFERENCES tenants (id),
  id         uuid NOT NULL DEFAULT uuidv7(),
  name       text NOT NULL,
  email      text,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id)
);

-- A room is a team: agents in the same room share team memories.
CREATE TABLE rooms (
  tenant_id  uuid NOT NULL REFERENCES tenants (id),
  id         uuid NOT NULL DEFAULT uuidv7(),
  name       text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id)
);

CREATE TABLE agents (
  tenant_id        uuid NOT NULL REFERENCES tenants (id),
  id               uuid NOT NULL DEFAULT uuidv7(),
  room_id          uuid,
  name             text NOT NULL,
  role             text NOT NULL,
  voice_provider   text,
  voice_id         text,
  appearance       jsonb NOT NULL DEFAULT '{}',
  role_config      jsonb NOT NULL DEFAULT '{}',
  learning_enabled boolean NOT NULL DEFAULT true,
  created_at       timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, room_id) REFERENCES rooms (tenant_id, id)
);
CREATE INDEX ON agents (tenant_id, room_id);

SELECT app.protect('tenants', 'id');
SELECT app.protect('users');
SELECT app.protect('rooms');
SELECT app.protect('agents');

-- Creating a tenant is a sign-up step for the owner role, not something the app role can do.
GRANT SELECT ON tenants, users, rooms, agents TO app_user, app_privacy;
GRANT INSERT ON users, rooms, agents TO app_user;
GRANT UPDATE (name, email) ON users TO app_user;
GRANT UPDATE (name) ON rooms TO app_user;
GRANT UPDATE (room_id, name, role, voice_provider, voice_id, appearance, role_config, learning_enabled)
  ON agents TO app_user;

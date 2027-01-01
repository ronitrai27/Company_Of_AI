-- 1. Every agent has versions, and every run keeps the one it started with.
-- 2. One agent can be revoked: it stops, and can't start again until it is restored.
-- 3. A run and its chat remember that they read private data. server/policy then limits which pages it opens.

-- ---------------------------------------------------------------- 1. versions

ALTER TABLE agents
  ADD COLUMN version integer NOT NULL DEFAULT 1,
  ADD COLUMN revoked_at timestamptz; -- null: it may work

-- What the agent was. A change adds a row, and no row is ever changed. The list of tools per role is
-- shared/tools.json, so its history is in git.
CREATE TABLE agent_versions (
  tenant_id   uuid NOT NULL,
  agent_id    uuid NOT NULL,
  version     integer NOT NULL,
  role        text NOT NULL,
  role_config jsonb NOT NULL, -- {model, instructions}
  apps        jsonb NOT NULL, -- {"gmail": "read"}
  created_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, agent_id, version),
  FOREIGN KEY (tenant_id, agent_id) REFERENCES agents (tenant_id, id)
);
SELECT app.protect('agent_versions');

-- The two functions that write versions run as the owner, because nobody else may.
CREATE FUNCTION app.save_version() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public
AS $$
BEGIN
  INSERT INTO public.agent_versions (tenant_id, agent_id, version, role, role_config, apps)
  SELECT NEW.tenant_id, NEW.id, NEW.version, NEW.role, NEW.role_config,
         coalesce(jsonb_object_agg(p.app, p.level) FILTER (WHERE p.app IS NOT NULL), '{}')
    FROM (SELECT 1) one
    LEFT JOIN public.agent_permissions p ON p.tenant_id = NEW.tenant_id AND p.agent_id = NEW.id;
  RETURN NULL;
END $$;

CREATE FUNCTION app.next_version() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.version := OLD.version + 1;
  RETURN NEW;
END $$;

-- Giving or taking an app permission changes what the agent can do, so that is a new version too.
CREATE FUNCTION app.version_after_permission() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public
AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND NEW.level = OLD.level THEN
    RETURN NULL;
  END IF;
  UPDATE public.agents SET version = version + 1
   WHERE tenant_id = coalesce(NEW.tenant_id, OLD.tenant_id) AND id = coalesce(NEW.agent_id, OLD.agent_id);
  RETURN NULL;
END $$;

INSERT INTO agent_versions (tenant_id, agent_id, version, role, role_config, apps)
SELECT a.tenant_id, a.id, a.version, a.role, a.role_config,
       coalesce((SELECT jsonb_object_agg(p.app, p.level) FROM agent_permissions p
                  WHERE p.tenant_id = a.tenant_id AND p.agent_id = a.id), '{}')
  FROM agents a;

CREATE TRIGGER next_version BEFORE UPDATE ON agents FOR EACH ROW
  WHEN ((NEW.role, NEW.role_config) IS DISTINCT FROM (OLD.role, OLD.role_config)) EXECUTE FUNCTION app.next_version();
CREATE TRIGGER first_version AFTER INSERT ON agents FOR EACH ROW EXECUTE FUNCTION app.save_version();
CREATE TRIGGER save_version AFTER UPDATE ON agents FOR EACH ROW
  WHEN (NEW.version <> OLD.version) EXECUTE FUNCTION app.save_version();
CREATE TRIGGER version_after_permission AFTER INSERT OR UPDATE OR DELETE ON agent_permissions
  FOR EACH ROW EXECUTE FUNCTION app.version_after_permission();

ALTER TABLE runs
  ADD COLUMN agent_version integer, -- null only for runs that ended before versions existed
  ADD FOREIGN KEY (tenant_id, agent_id, agent_version) REFERENCES agent_versions (tenant_id, agent_id, version);
UPDATE runs SET agent_version = 1 WHERE ended_at IS NULL;

-- Which run, version and step a cost or a web call belongs to. No link to runs: a run can be forgotten, its cost can't.
ALTER TABLE usage
  ADD COLUMN run_id uuid, ADD COLUMN agent_version integer, ADD COLUMN turn integer, ADD COLUMN place smallint;
ALTER TABLE web_calls
  ADD COLUMN run_id uuid, ADD COLUMN agent_version integer, ADD COLUMN turn integer, ADD COLUMN place smallint;
CREATE INDEX ON usage (tenant_id, run_id) WHERE run_id IS NOT NULL;
CREATE INDEX ON web_calls (tenant_id, run_id) WHERE run_id IS NOT NULL;

-- ---------------------------------------------------------------- 2. revoke one agent

-- Fills in the version, whatever the caller sent, and refuses a revoked agent. FOR SHARE makes a revoke or
-- a change that happens at the same moment wait, so no run slips through.
CREATE FUNCTION app.before_run() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
  revoked timestamptz;
BEGIN
  SELECT a.version, a.revoked_at INTO NEW.agent_version, revoked
    FROM agents a WHERE a.tenant_id = NEW.tenant_id AND a.id = NEW.agent_id FOR SHARE;
  IF revoked IS NOT NULL THEN
    RAISE EXCEPTION 'this agent is revoked' USING ERRCODE = 'AK001'; -- the web app looks for this code
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER before_run BEFORE INSERT ON runs FOR EACH ROW EXECUTE FUNCTION app.before_run();

CREATE FUNCTION app.stop_revoked() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  UPDATE runs SET stop_requested_at = clock_timestamp()
   WHERE tenant_id = NEW.tenant_id AND agent_id = NEW.id AND ended_at IS NULL AND stop_requested_at IS NULL;
  RETURN NULL;
END $$;
CREATE TRIGGER stop_revoked AFTER UPDATE ON agents FOR EACH ROW
  WHEN (OLD.revoked_at IS NULL AND NEW.revoked_at IS NOT NULL) EXECUTE FUNCTION app.stop_revoked();

-- ---------------------------------------------------------------- 3. private data was read

-- On the chat too: the next message starts a new run, and that one still knows the email of the run before.
ALTER TABLE runs ADD COLUMN read_private_at timestamptz;
ALTER TABLE sessions ADD COLUMN read_private_at timestamptz;

-- ---------------------------------------------------------------- who may do what

GRANT SELECT ON agent_versions TO app_user, app_privacy;
GRANT UPDATE (revoked_at) ON agents TO app_user;
GRANT UPDATE (read_private_at) ON runs, sessions TO app_user;

-- The worker reads what an agent is from the version of the run, so a run never changes halfway.
REVOKE SELECT (tenant_id, id, role) ON agents FROM worker_user;
GRANT SELECT ON agent_versions TO worker_user;

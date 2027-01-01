-- 1. An app is connected once, and each agent has its own list of tools in it. Settings then decide, for the
--    whole company, whether an action is done at once, waits for a yes, or is refused.
-- 2. The audit log keeps what matters (server/policy/src/db.rs, client/src/modules/audit/). For that, policy
--    looks up what a run already has in it.

-- ---------------------------------------------------------------- 1. tools per agent

-- Names from shared/tools.json. No row: what the role starts with. The Manager starts with everything but
-- deleting, everyone else with nothing.
ALTER TABLE agent_permissions
  ADD COLUMN tools text[] NOT NULL DEFAULT '{}' CHECK (cardinality(tools) <= 200 AND array_position(tools, NULL) IS NULL);
-- "read" and "write" could never be chosen in the app. If someone made a row by hand, it now holds no tools.
ALTER TABLE agent_permissions ALTER COLUMN tools DROP DEFAULT, DROP COLUMN level;
GRANT UPDATE (tools) ON agent_permissions TO app_user;

-- The same as in 0012, with the list of tools instead of the level: {"gmail": ["gmail_search"]}
CREATE OR REPLACE FUNCTION app.save_version() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public
AS $$
BEGIN
  INSERT INTO public.agent_versions (tenant_id, agent_id, version, role, role_config, apps)
  SELECT NEW.tenant_id, NEW.id, NEW.version, NEW.role, NEW.role_config,
         coalesce(jsonb_object_agg(p.app, to_jsonb(p.tools)) FILTER (WHERE p.app IS NOT NULL), '{}')
    FROM (SELECT 1) one
    LEFT JOIN public.agent_permissions p ON p.tenant_id = NEW.tenant_id AND p.agent_id = NEW.id;
  RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION app.version_after_permission() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public
AS $$
BEGIN
  IF TG_OP = 'UPDATE' AND NEW.tools = OLD.tools THEN
    RETURN NULL;
  END IF;
  UPDATE public.agents SET version = version + 1
   WHERE tenant_id = coalesce(NEW.tenant_id, OLD.tenant_id) AND id = coalesce(NEW.agent_id, OLD.agent_id);
  RETURN NULL;
END $$;

-- ---------------------------------------------------------------- 2. what a run already has in the log

CREATE INDEX audit_log_run ON audit_log (tenant_id, (detail ->> 'run_id'));

-- The leads the GTM agent found, as a .csv file in the Vault. It opens in Excel.

ALTER TABLE vault_files DROP CONSTRAINT vault_files_name_check;
ALTER TABLE vault_files ADD CONSTRAINT vault_files_name_check CHECK (name ~ '^[a-z0-9][a-z0-9-]{0,60}\.(md|txt|pdf|docx|csv)$');

-- One list for one run: saving again in the same run writes the same file. Returns its name, or NULL when there is
-- nobody to keep it for. The worker can't write to the Vault in any other way.
CREATE FUNCTION app.save_leads(from_run uuid, its_title text, its_rows text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
  asked runs;
  its_owner uuid;
  base text;
  found_name text;
  n int := 1;
BEGIN
  SELECT r.* INTO asked FROM runs r JOIN agents a ON a.tenant_id = r.tenant_id AND a.id = r.agent_id
   WHERE r.tenant_id = app.current_tenant() AND r.id = from_run AND r.ended_at IS NULL AND a.role = 'GTM';
  IF NOT FOUND THEN
    RETURN NULL;
  END IF;
  SELECT user_id INTO its_owner FROM sessions WHERE tenant_id = asked.tenant_id AND id = asked.session_id;
  IF its_owner IS NULL THEN
    RETURN NULL;
  END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended(its_owner::text, 27)); -- as app.file_research: no name twice
  UPDATE vault_files SET content = its_rows, updated_at = now()
   WHERE tenant_id = asked.tenant_id AND user_id = its_owner AND run_id = asked.id AND name LIKE '%.csv'
  RETURNING name INTO found_name;
  IF FOUND THEN
    RETURN found_name;
  END IF;
  base := trim(BOTH '-' FROM left(trim(BOTH '-' FROM regexp_replace(lower(its_title), '[^a-z0-9]+', '-', 'g')), 50));
  base := coalesce(nullif(base, ''), 'leads'); -- a title in another script
  found_name := base || '.csv';
  WHILE EXISTS (SELECT 1 FROM vault_files WHERE tenant_id = asked.tenant_id AND user_id = its_owner AND name = found_name) LOOP
    n := n + 1;
    found_name := base || '-' || n || '.csv';
  END LOOP;
  INSERT INTO vault_files (tenant_id, user_id, name, content, run_id)
  VALUES (asked.tenant_id, its_owner, found_name, its_rows, asked.id);
  RETURN found_name;
END $$;
REVOKE EXECUTE ON FUNCTION app.save_leads(uuid, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.save_leads(uuid, text, text) TO worker_user;

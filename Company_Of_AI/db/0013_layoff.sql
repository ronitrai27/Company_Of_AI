-- Laying off an agent (agents.revoked_at) ends everything it was doing: its runs stop, and now its open
-- cards are cancelled too. The Manager can't be laid off: it is the front door of the company.

UPDATE agents SET revoked_at = NULL WHERE role = 'Manager' AND revoked_at IS NOT NULL;
ALTER TABLE agents ADD CONSTRAINT manager_stays CHECK (role <> 'Manager' OR revoked_at IS NULL);

CREATE OR REPLACE FUNCTION app.stop_revoked() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  UPDATE runs SET stop_requested_at = clock_timestamp()
   WHERE tenant_id = NEW.tenant_id AND agent_id = NEW.id AND ended_at IS NULL AND stop_requested_at IS NULL;

  WITH gone AS (
    UPDATE cards SET status = 'cancelled', status_reason = 'the agent was laid off',
                     claimed_by = NULL, lease_until = NULL, updated_at = now()
     WHERE tenant_id = NEW.tenant_id AND owner_id = NEW.id AND status NOT IN ('done', 'failed', 'cancelled')
     RETURNING id
  )
  INSERT INTO card_events (tenant_id, card_id, agent_id, kind, text, idempotency_key)
  SELECT NEW.tenant_id, gone.id, NEW.id, 'status', 'cancelled: the agent was laid off',
         'laid-off:' || gone.id || ':' || NEW.revoked_at
    FROM gone;
  RETURN NULL;
END $$;

-- What a step thought, wrote and took, so a trace is complete after a refresh. And deleting a chat for good.
-- How words travel to the screen while they are being written: infra/workers/live.py.

ALTER TABLE run_steps
  ADD COLUMN reasoning       text NOT NULL DEFAULT '', -- the summary of its reasoning that the model gives out
  ADD COLUMN draft           text NOT NULL DEFAULT '', -- the answer so far, saved now and then. Empty once runs.result has it
  ADD COLUMN tokens_in       integer NOT NULL DEFAULT 0 CHECK (tokens_in >= 0),
  ADD COLUMN tokens_out      integer NOT NULL DEFAULT 0 CHECK (tokens_out >= 0),
  ADD COLUMN tokens_thinking integer NOT NULL DEFAULT 0 CHECK (tokens_thinking >= 0), -- part of tokens_out
  ADD COLUMN first_ms        integer CHECK (first_ms >= 0); -- from the start of the step to its first word

GRANT UPDATE (reasoning, draft, tokens_in, tokens_out, tokens_thinking, first_ms) ON run_steps TO worker_user;

-- ---------------------------------------------------------------- deleting a chat

-- The web app may not delete anything itself. This one function may, as app_privacy: that role has the same limits
-- between companies, so it can't touch another one. What was said, thought, looked up and read is gone. Cards stay on
-- the whiteboard, and so do the costs, the ledger and the audit log: they say what was done, not what was said.
CREATE FUNCTION app.forget_chat(chat uuid, owner_id uuid) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
  its_runs uuid[];
BEGIN
  IF NOT EXISTS (SELECT 1 FROM sessions WHERE id = chat AND user_id = owner_id) THEN
    RETURN 'gone';
  END IF;
  IF EXISTS (SELECT 1 FROM runs WHERE session_id = chat AND ended_at IS NULL) THEN
    RETURN 'working'; -- it would go on writing into rows that are not there
  END IF;
  its_runs := ARRAY(SELECT id FROM runs WHERE session_id = chat);
  DELETE FROM messages WHERE session_id = chat OR run_id = ANY (its_runs);
  DELETE FROM web_calls WHERE run_id = ANY (its_runs);
  DELETE FROM runs WHERE id = ANY (its_runs); -- with their steps
  DELETE FROM sessions WHERE id = chat;
  RETURN 'deleted';
END $$;
REVOKE EXECUTE ON FUNCTION app.forget_chat(uuid, uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION app.forget_chat(uuid, uuid) TO app_user;
GRANT CREATE ON SCHEMA app TO app_privacy; -- only to hand the function over
ALTER FUNCTION app.forget_chat(uuid, uuid) OWNER TO app_privacy;
REVOKE CREATE ON SCHEMA app FROM app_privacy;

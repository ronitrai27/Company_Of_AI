-- The worker (infra/workers) gets its own login. It runs the agents, so it may only save their work.
-- What agents are allowed to do (permissions, settings, budgets) and new runs come from the web app, as app_user.

DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'worker_user') THEN
    CREATE ROLE worker_user NOLOGIN;
  END IF;
END $$;
GRANT USAGE ON SCHEMA public, app TO worker_user;

GRANT SELECT ON runs, run_steps TO worker_user;
GRANT SELECT (tenant_id, id, role) ON agents TO worker_user;

-- No stop_requested_at: only a person stops a run, or takes a stop back.
GRANT UPDATE (status, result, tokens_in, tokens_out, usd, dispatched_at, started_at, ended_at) ON runs TO worker_user;
GRANT INSERT ON run_steps TO worker_user;
GRANT UPDATE (title, status, input, output, links, tries, started_at, ended_at) ON run_steps TO worker_user;
-- An agent's reply. No from_user_id: the worker can't write a message as if a person sent it.
GRANT INSERT (tenant_id, from_agent_id, session_id, run_id, text, idempotency_key) ON messages TO worker_user;

-- Only the worker looks for open runs of every company, so the web app loses that right.
REVOKE app_dispatch FROM app_user;
GRANT app_dispatch TO worker_user WITH INHERIT FALSE, SET TRUE;

-- server/policy accepts calls only for an open run. So a run that has ended must stay ended, whoever asks.
CREATE FUNCTION app.ended_stays_ended() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'this run has already ended';
END $$;
CREATE TRIGGER ended_stays_ended BEFORE UPDATE ON runs FOR EACH ROW
  WHEN (OLD.ended_at IS NOT NULL AND (NEW.ended_at, NEW.status) IS DISTINCT FROM (OLD.ended_at, OLD.status))
  EXECUTE FUNCTION app.ended_stays_ended();

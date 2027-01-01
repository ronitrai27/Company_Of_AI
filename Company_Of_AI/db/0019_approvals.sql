-- An action set to "Ask me" now waits for the founder instead of being refused.
-- 1. server/policy writes one row per action that waits: exactly what will be sent, and its hash.
-- 2. The founder accepts or rejects it in the web app. Only then policy runs it, once.
-- 3. The worker is told, and the run goes on where it stopped (LangGraph's interrupt, infra/workers/).
-- The row belongs to a step of the trace and stays there, so later you can see where a run stopped and what you said.

CREATE TABLE approvals (
  tenant_id    uuid NOT NULL REFERENCES tenants (id),
  id           uuid NOT NULL, -- the id of the call. One yes is good for this one call and no other
  run_id       uuid NOT NULL,
  turn         integer NOT NULL,
  place        smallint NOT NULL,
  agent_id     uuid NOT NULL,
  tool         text NOT NULL,
  kind         text NOT NULL CHECK (kind IN ('draft', 'edit', 'send', 'post', 'signup', 'spend', 'delete')),
  args         jsonb NOT NULL, -- what goes to the app, word for word. The founder sees this
  payload_hash text NOT NULL,  -- of args. Another letter needs another yes
  about        text NOT NULL DEFAULT '' CHECK (length(about) <= 6000), -- when args hold only an id: what is behind it, read from the app
  status       text NOT NULL DEFAULT 'waiting'
               CHECK (status IN ('waiting', 'accepted', 'rejected', 'expired', 'cancelled')), -- cancelled: the run ended first
  asked_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
  expires_at   timestamptz NOT NULL,
  decided_at   timestamptz,
  decided_by   uuid, -- the person. Nobody: it expired or was cancelled
  told_at      timestamptz, -- the waiting run has heard of the decision
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, run_id, turn, place) REFERENCES run_steps (tenant_id, run_id, turn, place) ON DELETE CASCADE,
  FOREIGN KEY (tenant_id, agent_id) REFERENCES agents (tenant_id, id),
  FOREIGN KEY (tenant_id, decided_by) REFERENCES users (tenant_id, id),
  CHECK ((status = 'waiting') = (decided_at IS NULL)),
  CHECK ((status IN ('accepted', 'rejected')) = (decided_by IS NOT NULL))
);
CREATE INDEX ON approvals (tenant_id, run_id, turn, place);
CREATE INDEX approvals_to_tell ON approvals (decided_at) WHERE decided_by IS NOT NULL AND told_at IS NULL;

ALTER TABLE run_steps DROP CONSTRAINT run_steps_status_check;
ALTER TABLE run_steps ADD CONSTRAINT run_steps_status_check
  CHECK (status IN ('queued', 'running', 'waiting', 'done', 'failed', 'stopped'));

-- ---------------------------------------------------------------- a decision is final

CREATE FUNCTION app.decision_is_final() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'this was already decided';
END $$;
CREATE TRIGGER decision_is_final BEFORE UPDATE ON approvals FOR EACH ROW
  WHEN (OLD.status <> 'waiting' AND (NEW.status, NEW.decided_at, NEW.decided_by) IS DISTINCT FROM (OLD.status, OLD.decided_at, OLD.decided_by))
  EXECUTE FUNCTION app.decision_is_final();

-- A run that ended (you pressed Stop, or it failed) needs no answer any more. As the owner, because the worker ends
-- runs and may not decide anything. One run only.
CREATE FUNCTION app.cancel_approvals() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
BEGIN
  UPDATE public.approvals SET status = 'cancelled', decided_at = clock_timestamp()
   WHERE tenant_id = NEW.tenant_id AND run_id = NEW.id AND status = 'waiting';
  RETURN NULL;
END $$;
CREATE TRIGGER cancel_approvals AFTER UPDATE ON runs FOR EACH ROW
  WHEN (OLD.ended_at IS NULL AND NEW.ended_at IS NOT NULL) EXECUTE FUNCTION app.cancel_approvals();

-- ---------------------------------------------------------------- telling others

-- The open panels show it as a change of its step. The dispatcher tells the waiting run.
CREATE FUNCTION app.tell_approvals() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM pg_notify('activity', json_build_object(
    'tenant', NEW.tenant_id, 'run', NEW.run_id, 'turn', NEW.turn, 'place', NEW.place)::text);
  IF NEW.decided_by IS NOT NULL AND NEW.told_at IS NULL THEN
    PERFORM pg_notify('dispatch', '');
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER tell_approvals AFTER INSERT OR UPDATE ON approvals FOR EACH ROW EXECUTE FUNCTION app.tell_approvals();

-- The same as in 0010, and also when a run starts to wait: then the next message of the chat may start.
CREATE OR REPLACE FUNCTION app.tell_runs() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM pg_notify('activity', json_build_object('tenant', NEW.tenant_id, 'agent', NEW.agent_id, 'run', NEW.id)::text);
  IF TG_OP = 'INSERT' OR NEW.stop_requested_at IS DISTINCT FROM OLD.stop_requested_at
     OR (NEW.ended_at IS NOT NULL AND NEW.kind = 'chat') OR (NEW.status = 'waiting' AND OLD.status <> 'waiting') THEN
    PERFORM pg_notify('dispatch', '');
  END IF;
  RETURN NULL;
END $$;

-- ---------------------------------------------------------------- who may do what

SELECT app.protect('approvals');

GRANT SELECT ON approvals TO app_user, app_privacy, worker_user;
GRANT INSERT (tenant_id, id, run_id, turn, place, agent_id, tool, kind, args, payload_hash, expires_at) ON approvals TO app_user;
GRANT UPDATE (status, decided_at, decided_by) ON approvals TO app_user;
-- The worker runs the agents, so it can never say yes
GRANT UPDATE (about, told_at) ON approvals TO worker_user;

-- The dispatcher passes decisions on for every company. It sees ids, never what was asked.
GRANT SELECT (tenant_id, id, run_id, decided_by, decided_at, told_at) ON approvals TO app_dispatch;
CREATE POLICY dispatch_sees_decisions ON approvals FOR SELECT TO app_dispatch USING (decided_by IS NOT NULL AND told_at IS NULL);

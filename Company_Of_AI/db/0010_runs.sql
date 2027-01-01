-- Chats (sessions), pieces of work (runs) and what happens inside them (run_steps).
-- The side panel shows these rows, and infra/workers does the work. Shapes: shared/activity.schema.json.

-- One chat between one person and one agent. Agents never share one.
CREATE TABLE sessions (
  tenant_id  uuid NOT NULL REFERENCES tenants (id),
  id         uuid NOT NULL DEFAULT uuidv7(),
  agent_id   uuid NOT NULL,
  user_id    uuid NOT NULL,
  title      text NOT NULL DEFAULT 'New chat' CHECK (length(title) BETWEEN 1 AND 120),
  created_at timestamptz NOT NULL DEFAULT now(),
  closed_at  timestamptz, -- a newer chat took its place. Its runs go on
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, id, agent_id),
  FOREIGN KEY (tenant_id, agent_id) REFERENCES agents (tenant_id, id),
  FOREIGN KEY (tenant_id, user_id) REFERENCES users (tenant_id, id)
);
CREATE UNIQUE INDEX one_open_chat ON sessions (tenant_id, agent_id, user_id) WHERE closed_at IS NULL;

-- One piece of work by one agent. The row waits here until the worker picks it up, so nothing is lost
-- while Temporal or the worker is down.
CREATE TABLE runs (
  tenant_id         uuid NOT NULL REFERENCES tenants (id),
  id                uuid NOT NULL DEFAULT uuidv7(),
  agent_id          uuid NOT NULL,
  session_id        uuid, -- the chat it belongs to
  card_id           uuid, -- or the card it works on
  kind              text NOT NULL CHECK (kind IN ('chat', 'background')),
  title             text NOT NULL CHECK (length(title) BETWEEN 1 AND 300),
  task              text NOT NULL CHECK (length(task) BETWEEN 1 AND 50000),
  status            text NOT NULL DEFAULT 'queued'
                    CHECK (status IN ('queued', 'running', 'waiting', 'done', 'failed', 'stopped')),
  result            text NOT NULL DEFAULT '', -- the answer, or why it failed
  tokens_in         bigint NOT NULL DEFAULT 0 CHECK (tokens_in >= 0),
  tokens_out        bigint NOT NULL DEFAULT 0 CHECK (tokens_out >= 0),
  usd               numeric(12, 6) NOT NULL DEFAULT 0 CHECK (usd >= 0),
  idempotency_key   text NOT NULL, -- the same request twice makes one run
  created_at        timestamptz NOT NULL DEFAULT now(),
  dispatched_at     timestamptz, -- Temporal has it
  stop_requested_at timestamptz,
  started_at        timestamptz,
  ended_at          timestamptz,
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, idempotency_key),
  FOREIGN KEY (tenant_id, agent_id) REFERENCES agents (tenant_id, id),
  FOREIGN KEY (tenant_id, session_id, agent_id) REFERENCES sessions (tenant_id, id, agent_id), -- only this agent's own chat
  FOREIGN KEY (tenant_id, card_id) REFERENCES cards (tenant_id, id),
  CHECK (kind <> 'chat' OR session_id IS NOT NULL),
  CHECK ((ended_at IS NOT NULL) = (status IN ('done', 'failed', 'stopped')))
);
CREATE INDEX ON runs (tenant_id, agent_id, created_at DESC);
CREATE INDEX ON runs (tenant_id, session_id, created_at) WHERE session_id IS NOT NULL;
CREATE INDEX runs_to_dispatch ON runs (created_at) WHERE status = 'queued' AND dispatched_at IS NULL;
CREATE INDEX runs_to_stop ON runs (stop_requested_at) WHERE stop_requested_at IS NOT NULL AND ended_at IS NULL;

-- One line of a run. Turn 1 place 0 is what the agent decided first, places 1, 2, 3 are the tools it then used
-- at the same time. The key is fixed before the step runs, so a retry updates its line and never adds one.
CREATE TABLE run_steps (
  tenant_id  uuid NOT NULL,
  run_id     uuid NOT NULL,
  turn       integer NOT NULL CHECK (turn >= 1),
  place      smallint NOT NULL CHECK (place >= 0),
  kind       text NOT NULL CHECK (kind IN ('progress', 'tool')),
  title      text NOT NULL CHECK (length(title) BETWEEN 1 AND 300), -- a short summary. Never the model's raw reasoning
  tool       text,
  status     text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'failed', 'stopped')),
  input      jsonb,
  output     text,
  links      jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(links) = 'array'), -- [{title, url}]
  tries      smallint NOT NULL DEFAULT 0,
  started_at timestamptz,
  ended_at   timestamptz,
  PRIMARY KEY (tenant_id, run_id, turn, place),
  FOREIGN KEY (tenant_id, run_id) REFERENCES runs (tenant_id, id) ON DELETE CASCADE,
  CHECK ((kind = 'tool') = (tool IS NOT NULL))
);

ALTER TABLE messages
  ADD COLUMN session_id uuid,
  ADD COLUMN run_id uuid,
  ADD FOREIGN KEY (tenant_id, session_id) REFERENCES sessions (tenant_id, id),
  ADD FOREIGN KEY (tenant_id, run_id) REFERENCES runs (tenant_id, id);
CREATE INDEX ON messages (tenant_id, session_id, created_at) WHERE session_id IS NOT NULL;

-- ---------------------------------------------------------------- telling others that something changed

-- Only ids travel: who listens reads the row itself, under row-level security.
CREATE FUNCTION app.tell_runs() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM pg_notify('activity', json_build_object('tenant', NEW.tenant_id, 'agent', NEW.agent_id, 'run', NEW.id)::text);
  -- the dispatcher has something to do: a new run, a stop, or the next message of a chat may start
  IF TG_OP = 'INSERT' OR NEW.stop_requested_at IS DISTINCT FROM OLD.stop_requested_at
     OR (NEW.ended_at IS NOT NULL AND NEW.kind = 'chat') THEN
    PERFORM pg_notify('dispatch', '');
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER tell_runs AFTER INSERT OR UPDATE ON runs FOR EACH ROW EXECUTE FUNCTION app.tell_runs();

CREATE FUNCTION app.tell_run_steps() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM pg_notify('activity', json_build_object(
    'tenant', NEW.tenant_id, 'run', NEW.run_id, 'turn', NEW.turn, 'place', NEW.place)::text);
  RETURN NULL;
END $$;
CREATE TRIGGER tell_run_steps AFTER INSERT OR UPDATE ON run_steps FOR EACH ROW EXECUTE FUNCTION app.tell_run_steps();

-- ---------------------------------------------------------------- who may do what

SELECT app.protect(t::regclass) FROM unnest(ARRAY['sessions', 'runs', 'run_steps']) AS t;

GRANT SELECT ON sessions, runs, run_steps TO app_user, app_privacy;
GRANT INSERT ON sessions, runs, run_steps TO app_user;
GRANT UPDATE (title, closed_at) ON sessions TO app_user;
GRANT UPDATE (status, result, tokens_in, tokens_out, usd, dispatched_at, stop_requested_at, started_at, ended_at) ON runs TO app_user;
GRANT UPDATE (title, status, input, output, links, tries, started_at, ended_at) ON run_steps TO app_user;
GRANT DELETE ON sessions, runs, run_steps TO app_privacy; -- "forget this"

-- The dispatcher starts the runs of every company, so it must see across them. This role can do only that:
-- it sees the ids of unfinished runs, never what they are about, and changes nothing.
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_dispatch') THEN
    CREATE ROLE app_dispatch NOLOGIN;
  END IF;
END $$;
GRANT USAGE ON SCHEMA public, app TO app_dispatch;
GRANT SELECT (tenant_id, id, session_id, kind, status, created_at, dispatched_at, stop_requested_at, ended_at) ON runs TO app_dispatch;
CREATE POLICY dispatch_sees_unfinished ON runs FOR SELECT TO app_dispatch USING (ended_at IS NULL);
GRANT app_dispatch TO app_user WITH INHERIT FALSE, SET TRUE;

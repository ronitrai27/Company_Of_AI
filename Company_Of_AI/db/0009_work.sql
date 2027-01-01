-- The whiteboard (goals and cards) and everything agents leave behind while they work: messages,
-- actions, web visits, cost, and an audit log. Words and shapes: shared/board.schema.json.
-- Why each part exists: P1 (verify), P2 (crash recovery) and P3 (cost) of the harness plan.

-- ---------------------------------------------------------------- the whiteboard

CREATE TABLE goals (
  tenant_id       uuid NOT NULL REFERENCES tenants (id),
  id              uuid NOT NULL DEFAULT uuidv7(),
  title           text NOT NULL CHECK (length(title) BETWEEN 1 AND 300),
  target          text, -- "50 qualified leads"
  deadline        timestamptz,
  status          text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'done', 'dropped')),
  idempotency_key text NOT NULL,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, idempotency_key)
);

CREATE TABLE cards (
  tenant_id       uuid NOT NULL REFERENCES tenants (id),
  id              uuid NOT NULL DEFAULT uuidv7(),
  goal_id         uuid,
  title           text NOT NULL CHECK (length(title) BETWEEN 1 AND 300),
  brief           text NOT NULL DEFAULT '', -- goal, audience, limits: what the worker reads
  output          text NOT NULL DEFAULT '', -- what to hand in, and where it goes
  done_when       jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(done_when) = 'array'),
  owner_id        uuid NOT NULL, -- the agent that does it
  made_by         uuid,          -- the agent that made it; null when you did
  deadline        timestamptz,
  status          text NOT NULL DEFAULT 'ready' CHECK (status IN
                  ('ready', 'in_progress', 'checking', 'delivering', 'done', 'needs_approval', 'blocked', 'failed', 'cancelled')),
  status_reason   text,
  budget          jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(budget) = 'object'),
  assumptions     jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(assumptions) = 'array'),
  artifacts       jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(artifacts) = 'array'),
  claimed_by      text, -- the run working on it. Free again once lease_until has passed
  lease_until     timestamptz,
  fix_rounds      smallint NOT NULL DEFAULT 0, -- how often the checker sent it back
  delivered_at    timestamptz,
  idempotency_key text NOT NULL, -- the same request twice makes one card
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, idempotency_key),
  FOREIGN KEY (tenant_id, goal_id) REFERENCES goals (tenant_id, id),
  FOREIGN KEY (tenant_id, owner_id) REFERENCES agents (tenant_id, id),
  FOREIGN KEY (tenant_id, made_by) REFERENCES agents (tenant_id, id),
  CHECK ((claimed_by IS NULL) = (lease_until IS NULL)),
  -- P1: nothing is done because someone says so
  CONSTRAINT done_means_delivered CHECK (status <> 'done' OR (
    delivered_at IS NOT NULL AND NOT jsonb_path_exists(done_when, '$[*] ? (!(@.done == true))')))
);
CREATE INDEX ON cards (tenant_id, owner_id, status);
CREATE INDEX ON cards (tenant_id, goal_id);

-- A card waits until every card it depends on is done.
CREATE TABLE card_dependencies (
  tenant_id  uuid NOT NULL,
  card_id    uuid NOT NULL,
  depends_on uuid NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, card_id, depends_on),
  FOREIGN KEY (tenant_id, card_id) REFERENCES cards (tenant_id, id),
  FOREIGN KEY (tenant_id, depends_on) REFERENCES cards (tenant_id, id),
  CHECK (card_id <> depends_on)
);
CREATE INDEX ON card_dependencies (tenant_id, depends_on);

-- The history of a card. Code writes it, so progress never depends on what a model remembers to say.
CREATE TABLE card_events (
  tenant_id       uuid NOT NULL,
  id              uuid NOT NULL DEFAULT uuidv7(),
  card_id         uuid NOT NULL,
  agent_id        uuid,
  kind            text NOT NULL CHECK (kind IN ('created', 'status', 'step', 'note', 'artifact', 'limit')),
  text            text NOT NULL DEFAULT '',
  detail          jsonb NOT NULL DEFAULT '{}',
  idempotency_key text NOT NULL,
  created_at      timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, idempotency_key),
  FOREIGN KEY (tenant_id, card_id) REFERENCES cards (tenant_id, id),
  FOREIGN KEY (tenant_id, agent_id) REFERENCES agents (tenant_id, id)
);
CREATE INDEX ON card_events (tenant_id, card_id, created_at);

-- What was asked and answered: you with an agent (chat), and agents with each other about a card.
CREATE TABLE messages (
  tenant_id       uuid NOT NULL REFERENCES tenants (id),
  id              uuid NOT NULL DEFAULT uuidv7(),
  kind            text NOT NULL DEFAULT 'chat' CHECK (kind IN ('chat', 'change', 'question', 'answer')),
  from_user_id    uuid,
  from_agent_id   uuid,
  to_agent_id     uuid, -- null: to you
  card_id         uuid,
  change_mode     text CHECK (change_mode IN ('interrupt', 'after')),
  text            text NOT NULL CHECK (length(text) BETWEEN 1 AND 50000),
  idempotency_key text NOT NULL,
  created_at      timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, idempotency_key),
  FOREIGN KEY (tenant_id, from_user_id) REFERENCES users (tenant_id, id),
  FOREIGN KEY (tenant_id, from_agent_id) REFERENCES agents (tenant_id, id),
  FOREIGN KEY (tenant_id, to_agent_id) REFERENCES agents (tenant_id, id),
  FOREIGN KEY (tenant_id, card_id) REFERENCES cards (tenant_id, id),
  CHECK (num_nonnulls(from_user_id, from_agent_id) = 1),
  CHECK (from_agent_id IS NOT NULL OR to_agent_id IS NOT NULL),
  CHECK (kind = 'chat' OR card_id IS NOT NULL),
  CHECK ((change_mode IS NOT NULL) = (kind = 'change'))
);
CREATE INDEX ON messages (tenant_id, created_at DESC);
CREATE INDEX ON messages (tenant_id, card_id, created_at) WHERE card_id IS NOT NULL;

-- ---------------------------------------------------------------- what agents did

-- P2: one row per action that changes something outside, written before the action runs.
-- After a crash we look here first, so nothing is sent twice.
CREATE TABLE ledger (
  tenant_id       uuid NOT NULL REFERENCES tenants (id),
  id              uuid NOT NULL DEFAULT uuidv7(),
  agent_id        uuid NOT NULL,
  card_id         uuid,
  job_id          uuid, -- a quick job. Those live in Temporal, not in a table
  step            text NOT NULL,
  tool            text NOT NULL,
  payload_hash    text NOT NULL,
  idempotency_key text NOT NULL,
  status          text NOT NULL DEFAULT 'started' CHECK (status IN ('started', 'succeeded', 'failed', 'unknown')),
  result          jsonb,
  external_id     text, -- the proof, such as Gmail's message id
  checked_at      timestamptz,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, idempotency_key),
  FOREIGN KEY (tenant_id, agent_id) REFERENCES agents (tenant_id, id),
  FOREIGN KEY (tenant_id, card_id) REFERENCES cards (tenant_id, id),
  CHECK (num_nonnulls(card_id, job_id) = 1)
);
CREATE INDEX ON ledger (tenant_id, card_id);

CREATE FUNCTION app.ledger_keep_success() RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'this action already succeeded: reuse its result, do not run it again';
END $$;
CREATE TRIGGER ledger_keep_success BEFORE UPDATE ON ledger
  FOR EACH ROW WHEN (OLD.status = 'succeeded') EXECUTE FUNCTION app.ledger_keep_success();

-- P3: what every model and tool call cost. A row is written before the call with the most it can cost
-- (reserved), so calls running at the same time can't spend the same money twice.
CREATE TABLE usage (
  tenant_id  uuid NOT NULL REFERENCES tenants (id),
  id         uuid NOT NULL DEFAULT uuidv7(), -- the call id
  agent_id   uuid NOT NULL,
  card_id    uuid,
  job_id     uuid,
  kind       text NOT NULL CHECK (kind IN ('model', 'tool')),
  name       text NOT NULL, -- the model or tool
  provider   text,
  units      jsonb NOT NULL DEFAULT '{}', -- tokens, credits
  usd        numeric(12, 6) NOT NULL CHECK (usd >= 0), -- list price
  reserved   boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, agent_id) REFERENCES agents (tenant_id, id),
  FOREIGN KEY (tenant_id, card_id) REFERENCES cards (tenant_id, id),
  CHECK (num_nonnulls(card_id, job_id) <= 1)
);
CREATE INDEX ON usage (tenant_id, created_at);
CREATE INDEX ON usage (tenant_id, card_id) WHERE card_id IS NOT NULL;

-- Every search and every page an agent opened, with the exact addresses. The row appears when the call
-- starts, so the office can show what is being searched right now.
CREATE TABLE web_calls (
  tenant_id   uuid NOT NULL REFERENCES tenants (id),
  id          uuid NOT NULL DEFAULT uuidv7(), -- the call id
  agent_id    uuid NOT NULL,
  card_id     uuid,
  job_id      uuid,
  tool        text NOT NULL,
  query       text NOT NULL, -- the words searched, or the address read
  status      text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'succeeded', 'failed')),
  provider    text,
  pages       jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(pages) = 'array'), -- [{url, title, text, date}]
  error       text,
  created_at  timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, agent_id) REFERENCES agents (tenant_id, id),
  FOREIGN KEY (tenant_id, card_id) REFERENCES cards (tenant_id, id)
);
CREATE INDEX ON web_calls (tenant_id, created_at DESC);
CREATE INDEX ON web_calls (tenant_id, card_id) WHERE card_id IS NOT NULL;

-- ---------------------------------------------------------------- what agents may do

-- An app is connected once for the company. This says which agent may use it, and how far. No row: not at all.
CREATE TABLE agent_permissions (
  tenant_id  uuid NOT NULL REFERENCES tenants (id),
  agent_id   uuid NOT NULL,
  app        text NOT NULL CHECK (app ~ '^[a-z0-9_]{2,40}$'),
  level      text NOT NULL CHECK (level IN ('read', 'write')),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, agent_id, app),
  FOREIGN KEY (tenant_id, agent_id) REFERENCES agents (tenant_id, id)
);

-- Who asked for what, and what we answered. Each row carries a hash of itself and of the row before it,
-- so a row that is changed or removed later breaks the chain, also when a database admin does it.
CREATE TABLE audit_log (
  tenant_id  uuid NOT NULL REFERENCES tenants (id),
  seq        bigint NOT NULL, -- 1, 2, 3 ... per company
  actor      text NOT NULL,   -- 'agent:<id>', 'user:<id>'
  action     text NOT NULL,   -- the tool, or what was changed
  decision   text NOT NULL CHECK (decision IN ('allowed', 'refused')),
  reason     text NOT NULL DEFAULT '',
  detail     jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL,
  prev_hash  text NOT NULL,
  hash       text NOT NULL,
  PRIMARY KEY (tenant_id, seq)
);

CREATE FUNCTION app.audit_hash(r public.audit_log) RETURNS text
LANGUAGE sql STABLE SET timezone = 'UTC'
AS $$
  SELECT encode(sha256(convert_to(jsonb_build_array(
    r.tenant_id, r.seq, r.actor, r.action, r.decision, r.reason, r.detail, r.created_at, r.prev_hash)::text, 'UTF8')), 'hex')
$$;

-- Fills in seq, time and hashes, whatever the caller sent. The lock makes rows of one company queue up.
CREATE FUNCTION app.audit_before_insert() RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended('audit:' || NEW.tenant_id, 0));
  SELECT a.seq + 1, a.hash INTO NEW.seq, NEW.prev_hash
    FROM public.audit_log a WHERE a.tenant_id = NEW.tenant_id ORDER BY a.seq DESC LIMIT 1;
  NEW.seq := coalesce(NEW.seq, 1);
  NEW.prev_hash := coalesce(NEW.prev_hash, '');
  NEW.created_at := clock_timestamp();
  NEW.hash := app.audit_hash(NEW);
  RETURN NEW;
END $$;
CREATE TRIGGER audit_before_insert BEFORE INSERT ON audit_log
  FOR EACH ROW EXECUTE FUNCTION app.audit_before_insert();

-- The first row of this company that does not fit the chain, or null when all is well.
-- It can't notice missing rows at the very end: for that, keep the newest hash somewhere else too.
CREATE FUNCTION app.audit_broken_at() RETURNS bigint
LANGUAGE sql STABLE
AS $$
  SELECT min(x.seq) FROM (
    SELECT a.seq, a.hash, a.prev_hash, app.audit_hash(a) AS real_hash,
           row_number() OVER (ORDER BY a.seq) AS place, lag(a.hash, 1, '') OVER (ORDER BY a.seq) AS before
    FROM public.audit_log a WHERE a.tenant_id = app.current_tenant()) x
  WHERE x.hash <> x.real_hash OR x.prev_hash <> x.before OR x.seq <> x.place
$$;

-- ---------------------------------------------------------------- who may do what

SELECT app.protect(t::regclass) FROM unnest(ARRAY[
  'goals', 'cards', 'card_dependencies', 'card_events', 'messages', 'ledger', 'usage', 'web_calls',
  'agent_permissions', 'audit_log']) AS t;

GRANT SELECT ON goals, cards, card_dependencies, card_events, messages, ledger, usage, web_calls,
  agent_permissions, audit_log TO app_user, app_privacy;

-- Append-only: insert, never update or delete.
GRANT INSERT ON card_events, messages, audit_log TO app_user;

GRANT INSERT ON goals, cards, ledger, usage, web_calls TO app_user;
GRANT INSERT, DELETE ON card_dependencies, agent_permissions TO app_user;
GRANT UPDATE (title, target, deadline, status, updated_at) ON goals TO app_user;
GRANT UPDATE (title, brief, output, done_when, owner_id, deadline, status, status_reason, budget, assumptions,
  artifacts, claimed_by, lease_until, fix_rounds, delivered_at, updated_at) ON cards TO app_user;
GRANT UPDATE (status, result, external_id, checked_at, updated_at) ON ledger TO app_user;
GRANT UPDATE (provider, units, usd, reserved) ON usage TO app_user;
GRANT UPDATE (status, provider, pages, error, finished_at) ON web_calls TO app_user;
GRANT UPDATE (level) ON agent_permissions TO app_user;

-- "Forget this" may remove what people wrote and what was read. The audit log, ledger and costs stay.
GRANT DELETE ON messages, web_calls, card_events TO app_privacy;

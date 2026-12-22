-- Memory. Design and rules: docs/MEMORY.md. Contract: shared/memory.schema.json.
-- Episodes are what happened (append-only). Memories are what was learned (versioned).

-- ---------------------------------------------------------------- what happened

CREATE TABLE episodes (
  tenant_id       uuid NOT NULL REFERENCES tenants (id),
  id              uuid NOT NULL DEFAULT uuidv7(), -- the runtime picks it when the run starts
  agent_id        uuid NOT NULL,
  user_id         uuid,
  source_type     text NOT NULL CHECK (source_type IN ('card', 'conversation', 'test')),
  source_id       text NOT NULL,
  idempotency_key text NOT NULL,
  goal            text NOT NULL,
  outcome         text NOT NULL CHECK (outcome IN ('success', 'partial', 'failure', 'unknown')),
  failure_reason  text,
  trace           jsonb,
  trace_s3_key    text,
  cost_usd        numeric(12, 6) NOT NULL DEFAULT 0 CHECK (cost_usd >= 0),
  started_at      timestamptz,
  ended_at        timestamptz,
  created_at      timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, idempotency_key),
  FOREIGN KEY (tenant_id, agent_id) REFERENCES agents (tenant_id, id),
  FOREIGN KEY (tenant_id, user_id) REFERENCES users (tenant_id, id)
);
CREATE INDEX ON episodes (tenant_id, agent_id, created_at DESC);

-- Written later by a background job, so it is separate: adding a summary must not edit the episode.
CREATE TABLE episode_summaries (
  tenant_id   uuid NOT NULL,
  episode_id  uuid NOT NULL,
  summary     text NOT NULL,
  embed_model text,
  embedding   vector,
  updated_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, episode_id),
  FOREIGN KEY (tenant_id, episode_id) REFERENCES episodes (tenant_id, id) ON DELETE CASCADE,
  CHECK ((embedding IS NULL) = (embed_model IS NULL))
);

CREATE TABLE feedback (
  tenant_id       uuid NOT NULL REFERENCES tenants (id),
  id              uuid NOT NULL DEFAULT uuidv7(),
  agent_id        uuid NOT NULL, -- who the feedback is about
  episode_id      uuid,          -- null when said mid-conversation, before the episode exists
  source          text NOT NULL CHECK (source IN ('founder', 'outcome', 'teammate', 'checker')),
  from_user_id    uuid,
  from_agent_id   uuid,
  verdict         text NOT NULL
                  CHECK (verdict IN ('accepted', 'edited', 'rejected', 'success', 'failure', 'statement')),
  before          text,
  after           text,
  note            text,
  idempotency_key text NOT NULL,
  created_at      timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, idempotency_key),
  FOREIGN KEY (tenant_id, agent_id) REFERENCES agents (tenant_id, id),
  FOREIGN KEY (tenant_id, episode_id) REFERENCES episodes (tenant_id, id) ON DELETE CASCADE,
  FOREIGN KEY (tenant_id, from_user_id) REFERENCES users (tenant_id, id),
  FOREIGN KEY (tenant_id, from_agent_id) REFERENCES agents (tenant_id, id)
);
CREATE INDEX ON feedback (tenant_id, episode_id);
CREATE INDEX ON feedback (tenant_id, agent_id, created_at DESC);

-- ---------------------------------------------------------------- what was learned

CREATE TABLE dream_runs (
  tenant_id       uuid NOT NULL REFERENCES tenants (id),
  id              uuid NOT NULL DEFAULT uuidv7(),
  agent_id        uuid NOT NULL,
  level           text NOT NULL CHECK (level IN ('micro', 'consolidation', 'deep')),
  input_window    jsonb NOT NULL, -- IDs only
  idempotency_key text NOT NULL,
  status          text NOT NULL DEFAULT 'running'
                  CHECK (status IN ('running', 'committed', 'skipped', 'failed')),
  proposal        jsonb,
  decisions       jsonb,
  error           text,
  cost_usd        numeric(12, 6) NOT NULL DEFAULT 0 CHECK (cost_usd >= 0),
  created_at      timestamptz NOT NULL DEFAULT now(),
  finished_at     timestamptz,
  PRIMARY KEY (tenant_id, id),
  UNIQUE (tenant_id, idempotency_key),
  FOREIGN KEY (tenant_id, agent_id) REFERENCES agents (tenant_id, id)
);

CREATE TABLE memories (
  tenant_id        uuid NOT NULL REFERENCES tenants (id),
  id               uuid NOT NULL DEFAULT uuidv7(),
  scope_type       text NOT NULL CHECK (scope_type IN ('agent', 'team', 'tenant', 'user')),
  scope_id         uuid NOT NULL,
  kind             text NOT NULL CHECK (kind IN ('fact', 'preference', 'lesson')),
  content          text NOT NULL CHECK (length(content) BETWEEN 1 AND 2000),
  entities         text[] NOT NULL DEFAULT '{}',
  importance       smallint NOT NULL CHECK (importance BETWEEN 1 AND 5),
  confidence       real NOT NULL CHECK (confidence BETWEEN 0 AND 1),
  trust            text NOT NULL
                   CHECK (trust IN ('founder', 'company_tool', 'teammate', 'agent', 'external')),
  status           text NOT NULL DEFAULT 'candidate'
                   CHECK (status IN ('candidate', 'active', 'disputed', 'superseded', 'archived')),
  version          integer NOT NULL DEFAULT 1,
  valid_from       timestamptz NOT NULL DEFAULT now(),
  valid_until      timestamptz,
  superseded_by    uuid,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  last_accessed_at timestamptz, -- filled in batches from memory_uses
  search_tsv       tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
  -- scope_id can mean four tables; these make each case a real foreign key.
  scope_agent_id   uuid GENERATED ALWAYS AS (CASE WHEN scope_type = 'agent' THEN scope_id END) STORED,
  scope_room_id    uuid GENERATED ALWAYS AS (CASE WHEN scope_type = 'team' THEN scope_id END) STORED,
  scope_user_id    uuid GENERATED ALWAYS AS (CASE WHEN scope_type = 'user' THEN scope_id END) STORED,
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, scope_agent_id) REFERENCES agents (tenant_id, id),
  FOREIGN KEY (tenant_id, scope_room_id) REFERENCES rooms (tenant_id, id),
  FOREIGN KEY (tenant_id, scope_user_id) REFERENCES users (tenant_id, id),
  FOREIGN KEY (tenant_id, superseded_by) REFERENCES memories (tenant_id, id)
    ON DELETE SET NULL (superseded_by),
  CHECK (scope_type <> 'tenant' OR scope_id = tenant_id),
  CHECK (superseded_by IS NULL OR (status = 'superseded' AND superseded_by <> id)),
  CHECK (valid_until IS NULL OR valid_until >= valid_from),
  -- Outside content (web, email) may support facts, never behaviour. See docs/MEMORY.md §5.
  CHECK (trust <> 'external' OR kind = 'fact')
);
CREATE INDEX ON memories (tenant_id, scope_type, scope_id) WHERE status = 'active';
CREATE INDEX ON memories (tenant_id, superseded_by) WHERE superseded_by IS NOT NULL;
CREATE INDEX ON memories USING gin (search_tsv);
CREATE INDEX ON memories USING gin (entities);

CREATE TABLE memory_versions (
  tenant_id    uuid NOT NULL,
  memory_id    uuid NOT NULL,
  version      integer NOT NULL,
  operation    text NOT NULL, -- create, update, supersede, dispute, rollback, ...
  snapshot     jsonb NOT NULL,
  reason       text,
  changed_by   text NOT NULL, -- 'user:<id>', 'agent:<id>', 'validator', ...
  dream_run_id uuid,
  created_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, memory_id, version),
  FOREIGN KEY (tenant_id, memory_id) REFERENCES memories (tenant_id, id) ON DELETE CASCADE,
  FOREIGN KEY (tenant_id, dream_run_id) REFERENCES dream_runs (tenant_id, id)
);

-- Triggers write the versions, so no code path can change a memory without leaving history.
-- The caller says who and why, in the same transaction, with set_config(..., true):
--   app.changed_by (required), app.change_op, app.change_reason, app.dream_run_id
CREATE FUNCTION app.memory_before_write() RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    NEW.version := 1;
    RETURN NEW;
  END IF;
  -- Reading a memory is not a change to it. (Generated columns are not computed yet here.)
  IF (to_jsonb(NEW) - '{last_accessed_at,search_tsv,scope_agent_id,scope_room_id,scope_user_id}'::text[])
   = (to_jsonb(OLD) - '{last_accessed_at,search_tsv,scope_agent_id,scope_room_id,scope_user_id}'::text[]) THEN
    RETURN NEW;
  END IF;
  NEW.version := OLD.version + 1;
  NEW.updated_at := now();
  RETURN NEW;
END $$;

CREATE FUNCTION app.memory_after_write() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public
AS $$
DECLARE
  who text := nullif(current_setting('app.changed_by', true), '');
BEGIN
  IF TG_OP = 'UPDATE' AND NEW.version = OLD.version THEN
    RETURN NULL;
  END IF;
  IF who IS NULL THEN
    RAISE EXCEPTION 'app.changed_by must be set to change a memory';
  END IF;
  INSERT INTO public.memory_versions
    (tenant_id, memory_id, version, operation, snapshot, reason, changed_by, dream_run_id)
  VALUES (
    NEW.tenant_id, NEW.id, NEW.version,
    coalesce(nullif(current_setting('app.change_op', true), ''),
             CASE TG_OP WHEN 'INSERT' THEN 'create' ELSE 'update' END),
    to_jsonb(NEW) - '{last_accessed_at,search_tsv,scope_agent_id,scope_room_id,scope_user_id}'::text[],
    nullif(current_setting('app.change_reason', true), ''),
    who,
    nullif(current_setting('app.dream_run_id', true), '')::uuid
  );
  RETURN NULL;
END $$;

CREATE TRIGGER memory_before_write BEFORE INSERT OR UPDATE ON memories
  FOR EACH ROW EXECUTE FUNCTION app.memory_before_write();
CREATE TRIGGER memory_after_write AFTER INSERT OR UPDATE ON memories
  FOR EACH ROW EXECUTE FUNCTION app.memory_after_write();

CREATE TABLE memory_evidence (
  tenant_id      uuid NOT NULL,
  id             uuid NOT NULL DEFAULT uuidv7(),
  memory_id      uuid NOT NULL,
  memory_version integer NOT NULL,
  episode_id     uuid,
  feedback_id    uuid,
  relation       text NOT NULL CHECK (relation IN ('supports', 'contradicts')),
  quote          text NOT NULL,
  created_at     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, memory_id, memory_version)
    REFERENCES memory_versions (tenant_id, memory_id, version) ON DELETE CASCADE,
  FOREIGN KEY (tenant_id, episode_id) REFERENCES episodes (tenant_id, id) ON DELETE CASCADE,
  FOREIGN KEY (tenant_id, feedback_id) REFERENCES feedback (tenant_id, id) ON DELETE CASCADE,
  CHECK (num_nonnulls(episode_id, feedback_id) = 1)
);
CREATE INDEX ON memory_evidence (tenant_id, memory_id);
CREATE INDEX ON memory_evidence (tenant_id, episode_id);
CREATE INDEX ON memory_evidence (tenant_id, feedback_id);

-- One row per memory and model, so a new model can be filled in next to the old one.
-- No vector index yet: exact search within a tenant until measured latency needs HNSW.
CREATE TABLE memory_embeddings (
  tenant_id      uuid NOT NULL,
  memory_id      uuid NOT NULL,
  embed_model    text NOT NULL,
  memory_version integer NOT NULL, -- older than memories.version means the embedding is stale
  embedding      vector NOT NULL,
  updated_at     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, memory_id, embed_model),
  FOREIGN KEY (tenant_id, memory_id, memory_version)
    REFERENCES memory_versions (tenant_id, memory_id, version) ON DELETE CASCADE
);

-- Which memories an agent was given. The runtime keeps them during the run and writes them
-- together with the episode.
CREATE TABLE memory_uses (
  tenant_id      uuid NOT NULL,
  episode_id     uuid NOT NULL,
  memory_id      uuid NOT NULL,
  memory_version integer NOT NULL,
  rank           smallint NOT NULL,
  score          real NOT NULL,
  created_at     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, episode_id, memory_id),
  FOREIGN KEY (tenant_id, episode_id) REFERENCES episodes (tenant_id, id) ON DELETE CASCADE,
  FOREIGN KEY (tenant_id, memory_id, memory_version)
    REFERENCES memory_versions (tenant_id, memory_id, version) ON DELETE CASCADE
);
CREATE INDEX ON memory_uses (tenant_id, memory_id);

-- ---------------------------------------------------------------- who may do what

SELECT app.protect(t::regclass) FROM unnest(ARRAY[
  'episodes', 'episode_summaries', 'feedback', 'dream_runs', 'memories',
  'memory_versions', 'memory_evidence', 'memory_embeddings', 'memory_uses']) AS t;

GRANT SELECT ON episodes, episode_summaries, feedback, dream_runs, memories,
  memory_versions, memory_evidence, memory_embeddings, memory_uses TO app_user, app_privacy;

-- Append-only: insert, never update or delete. memory_versions is written only by the trigger.
GRANT INSERT ON episodes, feedback, memory_evidence, memory_uses TO app_user;

GRANT INSERT, UPDATE ON episode_summaries, memory_embeddings TO app_user;
GRANT INSERT ON dream_runs, memories TO app_user;
GRANT UPDATE (status, proposal, decisions, error, cost_usd, finished_at) ON dream_runs TO app_user;
GRANT UPDATE (scope_type, scope_id, content, entities, importance, confidence, trust, status,
  valid_from, valid_until, superseded_by, last_accessed_at) ON memories TO app_user;

-- Deleting an episode or memory also removes everything hanging off it (ON DELETE CASCADE).
GRANT DELETE ON episodes, feedback, memories, dream_runs TO app_privacy;
GRANT UPDATE (proposal, decisions, error) ON dream_runs TO app_privacy;

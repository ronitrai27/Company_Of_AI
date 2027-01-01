-- The Manager writes cards on the whiteboard, and the open office hears of it at once.
-- 1. A card may wait there with nobody on it. for_role says which kind of agent fits.
-- 2. The worker may add cards and read what a Manager has to know: the chat, the whiteboard, the company.
-- 3. A change to a card is told to the web server, which repaints the whiteboard (client/src/modules/board/).

-- ---------------------------------------------------------------- 1. a card without an owner

ALTER TABLE cards ALTER COLUMN owner_id DROP NOT NULL;
ALTER TABLE cards ADD COLUMN for_role text NOT NULL DEFAULT '' CHECK (length(for_role) <= 60);
-- Work needs somebody who does it: only a card that waits, or was given up, can be nobody's
ALTER TABLE cards ADD CONSTRAINT work_has_an_owner CHECK (owner_id IS NOT NULL OR status IN ('ready', 'cancelled'));
CREATE INDEX ON cards (tenant_id, created_at DESC);

-- ---------------------------------------------------------------- 2. what the worker may do

GRANT SELECT (tenant_id, id, title, owner_id, for_role, deadline, status, status_reason, done_when, idempotency_key,
              created_at, updated_at) ON cards TO worker_user;
-- Always new and nobody's: no owner_id and no status, so the worker can't call a card done or give it to someone
GRANT INSERT (tenant_id, title, brief, done_when, for_role, made_by, deadline, idempotency_key) ON cards TO worker_user;
GRANT INSERT ON card_events TO worker_user;
GRANT SELECT (tenant_id, idempotency_key) ON card_events TO worker_user; -- "was this already written?"

GRANT SELECT (tenant_id, id, name) ON agents TO worker_user;
GRANT SELECT (tenant_id, id, session_id, run_id, from_user_id, text, created_at) ON messages TO worker_user;
GRANT SELECT (tenant_id, id, user_id) ON sessions TO worker_user;
GRANT SELECT (tenant_id, user_id, name, content) ON vault_files TO worker_user;
GRANT SELECT (tenant_id, settings) ON company_settings TO worker_user; -- the time zone

-- ---------------------------------------------------------------- 3. telling others that a card changed

-- Only ids travel, as in 0010: who listens reads the row itself, under row-level security.
CREATE FUNCTION app.tell_cards() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM pg_notify('board', json_build_object('tenant', NEW.tenant_id, 'card', NEW.id)::text);
  RETURN NULL;
END $$;
CREATE TRIGGER tell_cards AFTER INSERT OR UPDATE ON cards FOR EACH ROW EXECUTE FUNCTION app.tell_cards();

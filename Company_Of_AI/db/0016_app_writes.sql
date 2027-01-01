-- Agents can now change things in Gmail and Notion. The ledger gets a row before each change, so a crash or a
-- retry never does it twice. Until now a row needed a card, but the Manager also acts in a chat, without one.

ALTER TABLE ledger DROP CONSTRAINT ledger_check;
ALTER TABLE ledger ADD COLUMN run_id uuid; -- no link to runs: a run can be forgotten, what it did can't
ALTER TABLE ledger ADD CONSTRAINT ledger_belongs_to_work CHECK (num_nonnulls(card_id, job_id, run_id) >= 1);
CREATE INDEX ON ledger (tenant_id, run_id, tool, payload_hash) WHERE run_id IS NOT NULL;

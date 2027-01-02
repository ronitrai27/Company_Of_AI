// Server only. Reads the runs of one agent for the side panel, always as one company's tenant.
import type { PoolClient } from "pg";
import { record } from "@/modules/audit/server";
import type { Owner } from "@/modules/auth/session";
import { asTenant } from "@/modules/db/tenant";
import type { AgentId, AgentLook } from "@/modules/office/agents";
import type {
  Filed,
  Finished,
  Live,
  Run,
  Session,
  Snapshot,
  Step,
  Taken,
} from "./types";

/** What one panel looks at: an agent, and maybe one older chat of it. */
export type View = Owner & { agent: AgentId; session: string | null };

const MOST_RUNS = 30;
const MOST_STEPS = 1500;

const ms = (column: string) => `(extract(epoch FROM ${column}) * 1000)::float8`;

const RUN = `r.id, r.session_id AS "sessionId", r.kind, r.title, r.task, r.status, r.result,
  r.tokens_in::float8 AS "tokensIn", r.tokens_out::float8 AS "tokensOut", r.usd::float8 AS usd,
  r.stop_requested_at IS NOT NULL AS stopping, ${ms("r.created_at")} AS "createdAt",
  ${ms("r.started_at")} AS "startedAt", ${ms("r.ended_at")} AS "endedAt"`;

const STEP = `s.run_id AS "runId", s.turn, s.place, s.kind, s.title, s.tool, s.status, s.input,
  left(s.output, 8000) AS output, s.links, s.tries,
  s.reasoning, s.draft, s.tokens_in AS "tokensIn", s.tokens_out AS "tokensOut",
  s.tokens_thinking AS "tokensThinking",
  ${ms("s.started_at")} AS "startedAt", ${ms("s.ended_at")} AS "endedAt",
  (SELECT jsonb_build_object('id', p.id, 'status', p.status, 'args', p.args, 'about', p.about,
            'askedAt', ${ms("p.asked_at")}, 'decidedAt', ${ms("p.decided_at")})
     FROM approvals p WHERE p.run_id = s.run_id AND p.turn = s.turn AND p.place = s.place
    ORDER BY p.asked_at DESC LIMIT 1) AS approval`;

// $1 agent, $2 user, $3 an older chat or null. Without one: the open chat. Work belongs to the chat it was asked in, also in
// the background. Work from a card has no chat, so it is shown in the one that was open when it began (or the first), and in the open one
// while it goes on. Chats of other people in the company stay theirs.
const IN_VIEW = `r.agent_id = (SELECT id FROM agents WHERE slug = $1)
  AND CASE WHEN r.session_id IS NOT NULL
      THEN r.session_id IN (SELECT id FROM sessions WHERE user_id = $2 AND (id = $3 OR $3::uuid IS NULL AND closed_at IS NULL))
      ELSE $3::uuid IS NULL AND r.ended_at IS NULL
        OR $3::uuid IS NOT DISTINCT FROM (SELECT CASE WHEN s.closed_at IS NOT NULL THEN s.id END FROM sessions s
             WHERE s.agent_id = r.agent_id AND s.user_id = $2
             ORDER BY s.created_at > r.created_at, abs(extract(epoch FROM s.created_at - r.created_at)) LIMIT 1) END`;

const params = (view: View) => [view.agent, view.userId, view.session];

async function atWork(db: PoolClient) {
  const { rows } = await db.query<{ slug: string }>(
    `SELECT DISTINCT a.slug FROM runs r JOIN agents a ON a.id = r.agent_id
      WHERE r.ended_at IS NULL AND a.slug IS NOT NULL ORDER BY a.slug`,
  );
  return rows.map((r) => r.slug);
}

export function loadSnapshot(view: View): Promise<Snapshot> {
  return asTenant(view.tenantId, async (db) => {
    const sessions = await db.query<Session>(
      `SELECT id, title, ${ms("created_at")} AS "createdAt", closed_at IS NULL AS open FROM sessions
        WHERE agent_id = (SELECT id FROM agents WHERE slug = $1) AND user_id = $2
        ORDER BY created_at DESC LIMIT 50`,
      [view.agent, view.userId],
    );
    const runs = await db.query<Run>(
      `SELECT ${RUN} FROM runs r WHERE ${IN_VIEW}
        ORDER BY r.ended_at IS NULL DESC, r.created_at DESC LIMIT ${MOST_RUNS}`,
      params(view),
    );
    const steps = await db.query<Step>(
      `SELECT ${STEP} FROM run_steps s WHERE s.run_id = ANY($1)
        ORDER BY s.started_at DESC NULLS FIRST LIMIT ${MOST_STEPS}`,
      [runs.rows.map((r) => r.id)],
    );
    return {
      sessions: sessions.rows,
      runs: runs.rows,
      steps: steps.rows,
      agents: await atWork(db),
    };
  });
}

/** A chat answer older than this is long work, and the badge leaves it to the panel. */
const LIVE_MINUTES = 10;
/** An ended answer stays long enough to be read in the badge. */
const ENDED_SECONDS = 8;

/** What waits for your yes comes first. Otherwise the chat answer that is on its way, or ended just now. Other
 * background work is never it. */
export function loadLive({ tenantId, userId }: Owner): Promise<Live> {
  return asTenant(tenantId, async (db) => {
    const { rows } = await db.query<Run & { agent: string }>(
      `SELECT a.slug AS agent, ${RUN} FROM runs r JOIN agents a ON a.id = r.agent_id
        WHERE (r.session_id IS NULL OR r.session_id IN (SELECT id FROM sessions WHERE user_id = $1))
          AND (r.status = 'waiting' OR r.kind = 'chat'
            AND r.created_at > now() - make_interval(mins => ${LIVE_MINUTES})
            AND (r.ended_at IS NULL OR r.ended_at > now() - make_interval(secs => ${ENDED_SECONDS})))
        ORDER BY r.status = 'waiting' DESC, r.ended_at IS NULL DESC, r.started_at IS NULL, r.created_at DESC LIMIT 1`,
      [userId],
    );
    if (!rows.length) return null;
    const { agent, ...run } = rows[0];
    const steps = await db.query<Step>(
      `SELECT ${STEP} FROM run_steps s WHERE s.run_id = $1
        ORDER BY s.turn DESC, s.place DESC LIMIT 12`,
      [run.id],
    );
    return { agent, run, steps: steps.rows.reverse() };
  });
}

/** The newest background work of this user that is done. */
export function loadFinished({ tenantId, userId }: Owner): Promise<Finished> {
  return asTenant(tenantId, async (db) => {
    const { rows } = await db.query<NonNullable<Finished>>(
      `SELECT a.slug AS agent, ${ms("r.ended_at")} AS "endedAt" FROM runs r JOIN agents a ON a.id = r.agent_id
        WHERE r.kind = 'background' AND r.status = 'done' AND a.slug IS NOT NULL
          AND (r.session_id IS NULL OR r.session_id IN (SELECT id FROM sessions WHERE user_id = $1))
        ORDER BY r.ended_at DESC LIMIT 1`,
      [userId],
    );
    return rows[0] ?? null;
  });
}

/** The newest file of this user that came from an agent's work. */
export function loadFiled({ tenantId, userId }: Owner): Promise<Filed> {
  return asTenant(tenantId, async (db) => {
    const { rows } = await db.query<NonNullable<Filed>>(
      `SELECT a.slug AS agent, f.name, ${ms("f.created_at")} AS "savedAt" FROM vault_files f
         JOIN runs r ON r.id = f.run_id JOIN agents a ON a.id = r.agent_id
        WHERE f.user_id = $1 AND a.slug IS NOT NULL ORDER BY f.created_at DESC LIMIT 1`,
      [userId],
    );
    return rows[0] ?? null;
  });
}

/** The newest email of this user's chats that an agent attached a Vault file to. */
export function loadTaken({ tenantId, userId }: Owner): Promise<Taken> {
  return asTenant(tenantId, async (db) => {
    const { rows } = await db.query<NonNullable<Taken>>(
      `SELECT a.slug AS agent, ${ms("s.started_at")} AS "takenAt" FROM run_steps s
         JOIN runs r ON r.id = s.run_id JOIN agents a ON a.id = r.agent_id
         JOIN sessions c ON c.id = r.session_id
        WHERE c.user_id = $1 AND a.slug IS NOT NULL AND s.tool = 'gmail_send' AND s.started_at IS NOT NULL
          AND jsonb_typeof(s.input -> 'vault_files') = 'array' AND jsonb_array_length(s.input -> 'vault_files') > 0
        ORDER BY s.started_at DESC LIMIT 1`,
      [userId],
    );
    return rows[0] ?? null;
  });
}

export type StepKey = { run: string; turn: number; place: number };

/** The rows that changed, as far as this panel shows them. */
export function loadChanges(view: View, runIds: string[], keys: StepKey[]) {
  return asTenant(view.tenantId, async (db) => {
    const runs = runIds.length
      ? await db.query<Run>(
          `SELECT ${RUN} FROM runs r WHERE ${IN_VIEW} AND r.id = ANY($4)`,
          [...params(view), runIds],
        )
      : null;
    const steps = keys.length
      ? await db.query<Step>(
          `SELECT ${STEP} FROM run_steps s JOIN runs r ON r.id = s.run_id
             JOIN unnest($4::uuid[], $5::int[], $6::int[]) AS k (run, turn, place)
               ON s.run_id = k.run AND s.turn = k.turn AND s.place = k.place
            WHERE ${IN_VIEW}`,
          [
            ...params(view),
            keys.map((k) => k.run),
            keys.map((k) => k.turn),
            keys.map((k) => k.place),
          ],
        )
      : null;
    return {
      runs: runs?.rows ?? [],
      steps: steps?.rows ?? [],
      agents: runIds.length ? await atWork(db) : null,
    };
  });
}

/** Asks for a stop. The worker does it (infra/workers/dispatcher.py). False: it had already ended. */
export function stopRun({ tenantId }: Owner, id: string): Promise<boolean> {
  return asTenant(tenantId, async (db) => {
    const { rowCount } = await db.query(
      `UPDATE runs SET stop_requested_at = coalesce(stop_requested_at, clock_timestamp())
        WHERE id = $1 AND ended_at IS NULL`,
      [id],
    );
    return rowCount === 1;
  });
}

/** The founder's answer to an action that waits. False: there is nothing to answer (any more). What is accepted is the
 * saved row, word for word: server/policy compares its hash before it runs. */
export function decide(me: Owner, id: string, accept: boolean) {
  return asTenant(me.tenantId, async (db) => {
    const { rows } = await db.query(
      `UPDATE approvals p SET status = $2, decided_at = clock_timestamp(), decided_by = $3
         FROM runs r
        WHERE p.id = $1 AND p.status = 'waiting' AND p.expires_at > now()
          AND r.id = p.run_id AND r.ended_at IS NULL AND r.stop_requested_at IS NULL
          AND (r.session_id IS NULL OR r.session_id IN (SELECT id FROM sessions WHERE user_id = $3))
        RETURNING p.id AS call_id, p.run_id, p.tool, p.kind`,
      [id, accept ? "accepted" : "rejected", me.userId],
    );
    if (!rows.length) return false;
    const action = accept ? "approval.accepted" : "approval.rejected";
    await record(db, me, action, rows[0]);
    return true;
  });
}

/** An agent has a row only after something happened to it. A new one starts with the character's own name. */
export async function agentRow(
  db: PoolClient,
  tenantId: string,
  agent: AgentLook,
) {
  await db.query(
    `INSERT INTO agents (tenant_id, slug, name, role) VALUES ($1, $2, $3, $4)
     ON CONFLICT (tenant_id, slug) DO NOTHING`,
    [tenantId, agent.id, agent.name, agent.job],
  );
  const { rows } = await db.query<{ id: string }>(
    "SELECT id FROM agents WHERE slug = $1",
    [agent.id],
  );
  return rows[0].id;
}

/** Closes the open chat, if there is one, and opens an empty one. Work that is going on keeps going. */
export function newChat({ tenantId, userId }: Owner, agent: AgentLook) {
  return asTenant(tenantId, async (db) => {
    const agentId = await agentRow(db, tenantId, agent);
    await db.query(
      "UPDATE sessions SET closed_at = now() WHERE closed_at IS NULL AND user_id = $1 AND agent_id = $2",
      [userId, agentId],
    );
    await db.query(
      "INSERT INTO sessions (tenant_id, agent_id, user_id) VALUES ($1, $2, $3)",
      [tenantId, agentId, userId],
    );
  });
}

/** Removes a chat for good (db/0018_stream_and_forget.sql says what goes and what stays). */
export function deleteChat({ tenantId, userId }: Owner, id: string) {
  return asTenant(tenantId, async (db) => {
    const { rows } = await db.query<{ done: "deleted" | "working" | "gone" }>(
      "SELECT app.forget_chat($1, $2) AS done",
      [id, userId],
    );
    return rows[0].done;
  });
}

/** Saves the message and the run that answers it together, so one never exists without the other. */
export function sendMessage(
  { tenantId, userId }: Owner,
  agent: AgentLook,
  { id, text }: { id: string; text: string },
) {
  const title = text.replace(/\s+/g, " ").slice(0, 80);
  return asTenant(tenantId, async (db) => {
    const agentId = await agentRow(db, tenantId, agent);
    await db.query(
      `INSERT INTO sessions (tenant_id, agent_id, user_id) VALUES ($1, $2, $3)
       ON CONFLICT (tenant_id, agent_id, user_id) WHERE closed_at IS NULL DO NOTHING`,
      [tenantId, agentId, userId],
    );
    // A chat is named after its first message
    const { rows } = await db.query<{ id: string }>(
      `UPDATE sessions SET title = CASE WHEN title = 'New chat' THEN $3 ELSE title END
        WHERE agent_id = $1 AND user_id = $2 AND closed_at IS NULL RETURNING id`,
      [agentId, userId, title],
    );
    const session = rows[0].id;
    const run = await db.query<{ id: string }>(
      `INSERT INTO runs (tenant_id, agent_id, session_id, kind, title, task, idempotency_key)
       VALUES ($1, $2, $3, 'chat', $4, $5, $6)
       ON CONFLICT (tenant_id, idempotency_key) DO NOTHING RETURNING id`,
      [tenantId, agentId, session, title, text, `message:${id}`],
    );
    if (!run.rows.length) return; // sent before
    await db.query(
      `INSERT INTO messages (tenant_id, from_user_id, to_agent_id, session_id, run_id, text, idempotency_key)
       VALUES ($1, $2, $3, $4, $5, $6, $7)`,
      [
        tenantId,
        userId,
        agentId,
        session,
        run.rows[0].id,
        text,
        `message:${id}`,
      ],
    );
  });
}

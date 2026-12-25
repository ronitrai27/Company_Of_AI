// Server only. Reads and saves a company's agent settings, always as that company's tenant
// (row-level security, db/0001_core.sql).
import { Pool, type PoolClient } from "pg";
import { AGENTS, type AgentId } from "@/modules/office/agents";
import type { AgentSettings } from "./options";

const pool = new Pool({ connectionString: process.env.APP_DATABASE_URL });

async function asTenant<T>(
  tenantId: string,
  run: (db: PoolClient) => Promise<T>,
) {
  const db = await pool.connect();
  try {
    await db.query("BEGIN");
    // `true` = only for this transaction, so the next user of this connection starts clean
    await db.query("SELECT set_config('app.tenant_id', $1, true)", [tenantId]);
    const result = await run(db);
    await db.query("COMMIT");
    return result;
  } catch (error) {
    await db.query("ROLLBACK");
    throw error;
  } finally {
    db.release();
  }
}

/** Only the agents the user has changed. */
export function loadAgents(tenantId: string) {
  return asTenant(tenantId, async (db) => {
    const { rows } = await db.query<AgentSettings & { id: AgentId }>(
      `SELECT slug AS id, name, voice_id AS voice,
              role_config->>'model' AS model, role_config->>'instructions' AS instructions
         FROM agents WHERE slug IS NOT NULL`,
    );
    return rows;
  });
}

export function saveAgent(tenantId: string, id: AgentId, s: AgentSettings) {
  const role = AGENTS.find((a) => a.id === id)?.job; // fixed by the character, never by the user
  return asTenant(tenantId, (db) =>
    db.query(
      `INSERT INTO agents (tenant_id, slug, name, role, voice_provider, voice_id, role_config)
       VALUES ($1, $2, $3, $4, 'sarvam', $5, $6)
       ON CONFLICT (tenant_id, slug) DO UPDATE
         SET name = EXCLUDED.name, voice_provider = EXCLUDED.voice_provider,
             voice_id = EXCLUDED.voice_id, role_config = agents.role_config || EXCLUDED.role_config`,
      [
        tenantId,
        id,
        s.name,
        role,
        s.voice,
        { model: s.model, instructions: s.instructions },
      ],
    ),
  );
}

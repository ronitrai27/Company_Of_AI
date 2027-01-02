// Server only. Reads and saves a company's agent settings, always as that company's tenant.
import type { PoolClient } from "pg";
import { changesOf } from "@/modules/audit/entry";
import { record } from "@/modules/audit/server";
import type { Owner } from "@/modules/auth/session";
import { type SavedTools, startTools } from "@/modules/connections/tools";
import { asTenant } from "@/modules/db/tenant";
import { AGENTS, type AgentId } from "@/modules/office/agents";
import { defaultModel } from "./models";
import { type AgentSettings, DEFAULT_VOICE, DEPTHS } from "./options";

/** Only the agents that have a row: the user changed them, or they had work. */
export function loadAgents(tenantId: string) {
  return asTenant(tenantId, async (db) => {
    const { rows } = await db.query<
      AgentSettings & { id: AgentId; revoked: boolean }
    >(
      `SELECT slug AS id, name, voice_id AS voice,
              role_config->>'model' AS model, role_config->>'work_model' AS "workModel",
              role_config->>'instructions' AS instructions,
              coalesce(role_config->>'depth', 'neutral') AS depth,
              revoked_at IS NOT NULL AS revoked
         FROM agents WHERE slug IS NOT NULL`,
    );
    return rows;
  });
}

/** What is saved now, and what the character starts with where nothing is. The row stays locked until we are done. */
async function current(db: PoolClient, id: AgentId) {
  const look = AGENTS.find((a) => a.id === id) ?? AGENTS[0];
  const { rows } = await db.query<
    { [K in keyof AgentSettings]: AgentSettings[K] | null } & {
      revoked: boolean;
    }
  >(
    `SELECT name, voice_id AS voice, role_config->>'model' AS model, role_config->>'work_model' AS "workModel",
            role_config->>'instructions' AS instructions, role_config->>'depth' AS depth, revoked_at IS NOT NULL AS revoked
       FROM agents WHERE slug = $1 FOR UPDATE`,
    [id],
  );
  const saved = rows[0];
  return {
    role: look.job, // fixed by the character, never by the user
    revoked: saved?.revoked ?? false,
    settings: {
      name: saved?.name ?? look.name,
      voice: saved?.voice ?? DEFAULT_VOICE[id],
      model: saved?.model ?? defaultModel(),
      workModel: saved?.workModel ?? "",
      instructions: saved?.instructions ?? "",
      depth: saved?.depth ?? DEPTHS[0].id,
    },
  };
}

export function saveAgent(me: Owner, id: AgentId, s: AgentSettings) {
  return asTenant(me.tenantId, async (db) => {
    const { role, settings } = await current(db, id);
    await db.query(
      `INSERT INTO agents (tenant_id, slug, name, role, voice_provider, voice_id, role_config)
       VALUES ($1, $2, $3, $4, 'sarvam', $5, $6)
       ON CONFLICT (tenant_id, slug) DO UPDATE
         SET name = EXCLUDED.name, voice_provider = EXCLUDED.voice_provider,
             voice_id = EXCLUDED.voice_id, role_config = agents.role_config || EXCLUDED.role_config`,
      [
        me.tenantId,
        id,
        s.name,
        role,
        s.voice,
        {
          model: s.model,
          work_model: s.workModel,
          instructions: s.instructions,
          ...(role === "Researcher" && { depth: s.depth }),
        },
      ],
    );
    const changes = changesOf(settings, s).map((change) =>
      // The words themselves are in agent_versions
      change.what === "instructions" ? { what: change.what } : change,
    );
    if (changes.length)
      await record(db, me, "agent.changed", {
        agent: id,
        name: settings.name,
        changes,
      });
  });
}

/** Lays one agent off, or hires them again. The database ends their open work too (db/0013_layoff.sql). */
export function revokeAgent(me: Owner, id: AgentId, revoked: boolean) {
  return asTenant(me.tenantId, async (db) => {
    const now = await current(db, id);
    if (now.revoked === revoked) return;
    await db.query(
      `INSERT INTO agents (tenant_id, slug, name, role, revoked_at)
       VALUES ($1, $2, $3, $4, CASE WHEN $5 THEN now() END)
       ON CONFLICT (tenant_id, slug) DO UPDATE
         SET revoked_at = CASE WHEN $5 THEN coalesce(agents.revoked_at, now()) END`,
      [me.tenantId, id, now.settings.name, now.role, revoked],
    );
    await record(db, me, revoked ? "agent.laid_off" : "agent.hired", {
      agent: id,
      name: now.settings.name,
    });
  });
}

/** Which tools of the connected apps an agent has. Apps that were never changed are left out. */
export function loadTools(tenantId: string, id: AgentId): Promise<SavedTools> {
  return asTenant(tenantId, async (db) => {
    const { rows } = await db.query<{ app: string; tools: string[] }>(
      `SELECT p.app, p.tools FROM agent_permissions p JOIN agents a ON a.id = p.agent_id WHERE a.slug = $1`,
      [id],
    );
    return Object.fromEntries(rows.map((r) => [r.app, r.tools]));
  });
}

/** Counts from the agent's next tool call: server/policy reads it every time. */
export function saveTools(
  me: Owner,
  id: AgentId,
  app: string,
  tools: string[],
) {
  return asTenant(me.tenantId, async (db) => {
    const { role, settings } = await current(db, id);
    await db.query(
      `INSERT INTO agents (tenant_id, slug, name, role) VALUES ($1, $2, $3, $4)
       ON CONFLICT (tenant_id, slug) DO NOTHING`,
      [me.tenantId, id, settings.name, role],
    );
    // Locks the agent, so two saves at the same moment go one after the other
    const agent = await db.query<{ id: string }>(
      "SELECT id FROM agents WHERE slug = $1 FOR UPDATE",
      [id],
    );
    const agentId = agent.rows[0].id;
    const saved = await db.query<{ tools: string[] }>(
      "SELECT tools FROM agent_permissions WHERE agent_id = $1 AND app = $2",
      [agentId, app],
    );
    const before = saved.rows[0]?.tools ?? startTools(role, app);
    const on = tools.filter((tool) => !before.includes(tool));
    const off = before.filter((tool) => !tools.includes(tool));
    if (!on.length && !off.length) return;

    await db.query(
      `INSERT INTO agent_permissions (tenant_id, agent_id, app, tools) VALUES ($1, $2, $3, $4)
       ON CONFLICT (tenant_id, agent_id, app) DO UPDATE SET tools = EXCLUDED.tools`,
      [me.tenantId, agentId, app, tools],
    );
    await record(db, me, "app.tools", {
      agent: id,
      name: settings.name,
      app,
      on,
      off,
    });
  });
}

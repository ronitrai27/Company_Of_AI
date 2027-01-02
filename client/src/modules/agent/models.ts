// Server only. The keys .env has for models, the model an agent uses when none was chosen, and the models added in
// the app (company_settings "models"). The same choices as in agent/agents/shared/providers.py.
import type { Owner } from "@/modules/auth/session";
import { asTenant } from "@/modules/db/tenant";
import { type AddedModel, addedId, addedModel, MODELS } from "./options";

const HOSTS: Record<string, string> = {
  "openrouter.ai": "OPENROUTER_API_KEY",
  "api.sarvam.ai": "SARVAM_API_KEY",
};

/** Which key of .env goes to this address. A key is only ever sent to its own maker, and only over https. */
export const keyName = (url: string) => {
  const { protocol, hostname } = new URL(url);
  return protocol === "https:" ? (HOSTS[hostname] ?? "") : "";
};

/** The key in .env this model needs and does not have. Empty: nothing is missing. */
export const missingKey = (model: string) => {
  const url = addedModel(model)?.url;
  let name = url ? keyName(url) : "";
  if (model.startsWith("sarvam:")) name = "SARVAM_API_KEY";
  return name && !process.env[name] ? name : "";
};

/** What an agent uses when none was chosen. */
export const defaultModel = () => {
  if (process.env.OPENAI_API_KEY) return MODELS[0].id;
  if (process.env.ANTHROPIC_API_KEY) return "claude-haiku-5-5";
  if (process.env.SARVAM_API_KEY) return "sarvam:deepseekv4.1-flash-1214";
  return MODELS[0].id;
};

/** The models added in the app, as ids. */
export const addedModels = (tenantId: string) =>
  asTenant(tenantId, async (db) => {
    const { rows } = await db.query<{ models: AddedModel[] | null }>(
      "SELECT settings->'models' AS models FROM company_settings",
    );
    return (rows[0]?.models ?? []).map(addedId);
  });

/** Adding one that is there already changes nothing. */
export const addModel = (me: Owner, model: AddedModel) =>
  asTenant(me.tenantId, (db) =>
    db.query(
      `INSERT INTO company_settings AS c (tenant_id, settings)
       VALUES ($1, jsonb_build_object('models', jsonb_build_array($2::jsonb)))
       ON CONFLICT (tenant_id) DO UPDATE
         SET settings = jsonb_set(c.settings, '{models}', coalesce(c.settings->'models', '[]') || $2::jsonb),
             updated_at = now()
         WHERE NOT coalesce(c.settings->'models', '[]') @> jsonb_build_array($2::jsonb)`,
      [me.tenantId, JSON.stringify(model)],
    ),
  );

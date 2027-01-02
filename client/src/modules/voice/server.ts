// Server only. Asks the voice server (agent/voice) for a call. It answers only on this computer, never to a browser.
import { agentRow } from "@/modules/activity/server";
import { defaultModel } from "@/modules/agent/models";
import { DEFAULT_VOICE, VOICES } from "@/modules/agent/options";
import type { Owner } from "@/modules/auth/session";
import { asTenant } from "@/modules/db/tenant";
import type { AgentLook } from "@/modules/office/agents";

/** Empty: this installation has no voice server. */
const URL = process.env.VOICE_URL ?? "http://127.0.0.1:8091";

export async function voiceReady() {
  if (!URL) return false;
  const res = await fetch(`${URL}/health`, {
    cache: "no-store",
    signal: AbortSignal.timeout(2000),
  }).catch(() => null);
  return res?.ok ? (await res.json()).ready === true : false;
}

/** The name, the voice and the model as they are saved now. Null: laid off. */
function wishFor(me: Owner, look: AgentLook) {
  return asTenant(me.tenantId, async (db) => {
    const id = await agentRow(db, me.tenantId, look);
    const { rows } = await db.query<{
      name: string;
      voice: string | null;
      model: string | null;
      gone: boolean;
    }>(
      `SELECT name, voice_id AS voice, role_config->>'model' AS model, revoked_at IS NOT NULL AS gone
         FROM agents WHERE id = $1`,
      [id],
    );
    const { name, gone } = rows[0];
    if (gone) return null;
    const voice = rows[0].voice ?? DEFAULT_VOICE[look.id];
    const man = VOICES.find((v) => v.id === voice)?.note.startsWith("Male");
    const model = rows[0].model || defaultModel();
    return {
      tenant: me.tenantId,
      user: me.userId,
      agent: { id, name, role: look.job, voice, man: man ?? false, model },
    };
  });
}

export async function askForCall(me: Owner, look: AgentLook) {
  const wish = await wishFor(me, look);
  if (!wish) return new Response("this agent is laid off", { status: 409 });
  if (!URL) return new Response("no voice server", { status: 503 });
  const res = await fetch(`${URL}/call`, {
    method: "POST",
    body: JSON.stringify(wish),
    signal: AbortSignal.timeout(15_000),
  }).catch(() => null);
  if (res?.ok) return Response.json(await res.json());
  console.error("voice server", res?.status, await res?.text());
  const status = res?.status === 503 ? 503 : 502;
  return new Response("the call did not start", { status });
}

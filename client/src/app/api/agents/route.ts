// GET: the agents this company has changed. PUT: save one of them. PATCH { id, revoked }: lay one off or hire them again.
import {
  cleanName,
  INSTRUCTIONS_MAX,
  isModel,
  isVoice,
} from "@/modules/agent/options";
import { loadAgents, revokeAgent, saveAgent } from "@/modules/agent/server";
import { owner } from "@/modules/auth/session";
import { AGENTS, MANAGER } from "@/modules/office/agents";

export async function GET() {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });
  return Response.json(await loadAgents(me.tenantId));
}

export async function PUT(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const body = await request.json().catch(() => null);
  const id = AGENTS.find((a) => a.id === body?.id)?.id;
  const name = cleanName(body?.name);
  const { voice, model, instructions } = body ?? {};
  if (
    !id ||
    !name ||
    !isVoice(voice) ||
    !isModel(model) ||
    typeof instructions !== "string" ||
    instructions.length > INSTRUCTIONS_MAX
  )
    return new Response("invalid agent settings", { status: 400 });

  await saveAgent(me, id, { name, voice, model, instructions });
  return new Response(null, { status: 204 });
}

export async function PATCH(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const body = await request.json().catch(() => null);
  const id = AGENTS.find((a) => a.id === body?.id)?.id;
  if (!id || typeof body.revoked !== "boolean")
    return new Response("invalid request", { status: 400 });
  if (id === MANAGER && body.revoked)
    return new Response("the manager always stays", { status: 400 });

  await revokeAgent(me, id, body.revoked);
  return new Response(null, { status: 204 });
}

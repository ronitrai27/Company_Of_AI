// GET: can agents be called here? POST { agent }: start a voice call with one. Contract: shared/call.schema.json
import { owner } from "@/modules/auth/session";
import { AGENTS } from "@/modules/office/agents";
import { askForCall, voiceReady } from "@/modules/voice/server";

export async function GET() {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });
  return Response.json({ ready: await voiceReady() });
}

export async function POST(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const body = await request.json().catch(() => null);
  const agent = AGENTS.find((a) => a.id === body?.agent);
  if (!agent) return new Response("unknown agent", { status: 400 });
  return askForCall(me, agent);
}

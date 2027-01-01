// POST { agent }: start a new chat with this agent. The old one stays in the history.
import { newChat } from "@/modules/activity/server";
import { owner } from "@/modules/auth/session";
import { AGENTS } from "@/modules/office/agents";

export async function POST(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const body = await request.json().catch(() => null);
  const agent = AGENTS.find((a) => a.id === body?.agent);
  if (!agent) return new Response("invalid agent", { status: 400 });

  await newChat(me, agent);
  return new Response(null, { status: 204 });
}

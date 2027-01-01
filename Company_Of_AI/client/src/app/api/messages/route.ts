// POST { id, agent, text, timeZone }: say something to an agent, in the open chat with it. The worker makes it answer.
// The browser picks the id, so the same message sent twice is one message.
import { z } from "zod";
import { sendMessage } from "@/modules/activity/server";
import { owner } from "@/modules/auth/session";
import { AGENTS } from "@/modules/office/agents";
import { isTimeZone } from "@/modules/settings/options";
import { startTimeZone } from "@/modules/settings/server";

const Message = z.object({
  id: z.uuid(),
  agent: z.string(),
  text: z.string().trim().min(1).max(20_000),
  timeZone: z.string().max(64).refine(isTimeZone).optional(),
});

export async function POST(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const body = Message.safeParse(await request.json().catch(() => null));
  const agent = AGENTS.find((a) => a.id === body.data?.agent);
  if (!body.success || !agent)
    return new Response("invalid message", { status: 400 });

  if (body.data.timeZone) await startTimeZone(me.tenantId, body.data.timeZone);
  try {
    await sendMessage(me, agent, body.data);
  } catch (error) {
    // AK001: the database starts no run for a revoked agent
    if ((error as { code?: string }).code !== "AK001") throw error;
    return new Response("this agent is laid off", { status: 409 });
  }
  return new Response(null, { status: 204 });
}

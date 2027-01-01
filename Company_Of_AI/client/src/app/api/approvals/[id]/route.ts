// POST { accept }: your answer to an action that waits for you. The worker then goes on with it, or tells the agent no.
import { z } from "zod";
import { decide } from "@/modules/activity/server";
import { owner } from "@/modules/auth/session";

const Answer = z.object({ accept: z.boolean() });

export async function POST(
  request: Request,
  { params }: RouteContext<"/api/approvals/[id]">,
) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const id = z.uuid().safeParse((await params).id);
  const body = Answer.safeParse(await request.json().catch(() => null));
  if (!id.success || !body.success)
    return new Response("invalid answer", { status: 400 });

  if (!(await decide(me, id.data, body.data.accept)))
    return new Response("nothing waits for this answer", { status: 409 });
  return new Response(null, { status: 204 });
}

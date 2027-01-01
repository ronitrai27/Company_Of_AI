// POST: stop this run. The agent's other runs go on.
import { z } from "zod";
import { stopRun } from "@/modules/activity/server";
import { owner } from "@/modules/auth/session";

export async function POST(
  _: Request,
  { params }: RouteContext<"/api/runs/[id]/stop">,
) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const id = z.uuid().safeParse((await params).id);
  if (!id.success) return new Response("invalid run", { status: 400 });

  if (!(await stopRun(me, id.data)))
    return new Response("it has already ended", { status: 409 });
  return new Response(null, { status: 204 });
}

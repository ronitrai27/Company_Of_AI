// DELETE: remove one chat for good, with everything that was said and looked up in it.
import { z } from "zod";
import { deleteChat } from "@/modules/activity/server";
import { owner } from "@/modules/auth/session";

export async function DELETE(
  _: Request,
  { params }: RouteContext<"/api/sessions/[id]">,
) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const id = z.uuid().safeParse((await params).id);
  if (!id.success) return new Response("invalid chat", { status: 400 });

  if ((await deleteChat(me, id.data)) === "working")
    return new Response("an agent is still working in it", { status: 409 });
  return new Response(null, { status: 204 }); // also when it was already gone
}

// POST: start connecting an app; answers with the page to log in on. DELETE: disconnect it.
import {
  answer,
  disconnect,
  findApp,
  loginPage,
} from "@/modules/connections/server";

type Context = RouteContext<"/api/connections/[app]">;

export async function POST(_: Request, { params }: Context) {
  const app = findApp((await params).app);
  if (!app) return new Response("unknown app", { status: 404 });
  return answer(async (me) =>
    Response.json({ url: await loginPage(me.tenantId, app) }),
  );
}

export async function DELETE(_: Request, { params }: Context) {
  const app = findApp((await params).app);
  if (!app) return new Response("unknown app", { status: 404 });
  return answer(async (me) => {
    await disconnect(me, app);
    return new Response(null, { status: 204 });
  });
}

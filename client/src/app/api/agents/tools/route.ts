// Which tools of the connected apps one agent has. GET ?agent=rox. PUT { agent, app, tools }: the whole list of one app.
// Contract: Tools in shared/agent-settings.schema.json
import { loadTools, saveTools } from "@/modules/agent/server";
import { owner } from "@/modules/auth/session";
import { canUse, toolsOf } from "@/modules/connections/tools";
import { AGENTS } from "@/modules/office/agents";
import { DEFAULTS } from "@/modules/settings/options";
import { loadSettings } from "@/modules/settings/server";

const findAgent = (id: unknown) => AGENTS.find((a) => a.id === id);

export async function GET(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const id = findAgent(new URL(request.url).searchParams.get("agent"))?.id;
  if (!id) return new Response("unknown agent", { status: 404 });

  const [tools, settings] = await Promise.all([
    loadTools(me.tenantId, id),
    loadSettings(me.tenantId),
  ]);
  const {
    drafts,
    edits,
    send,
    post,
    spend,
    delete: remove,
  } = settings ?? DEFAULTS;
  return Response.json({
    tools,
    modes: { drafts, edits, send, post, spend, delete: remove },
  });
}

export async function PUT(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const body = await request.json().catch(() => null);
  const agent = findAgent(body?.agent);
  const known = toolsOf(body?.app, agent?.job);
  const { tools } = body ?? {};
  if (
    !agent ||
    !canUse(agent.job, body.app) ||
    !Array.isArray(tools) ||
    !tools.every((tool) => known.includes(tool))
  )
    return new Response("invalid tools", { status: 400 });

  // In our own order and without doubles, so the same choice is always saved the same way
  await saveTools(
    me,
    agent.id,
    body.app,
    known.filter((tool) => tools.includes(tool)),
  );
  return new Response(null, { status: 204 });
}

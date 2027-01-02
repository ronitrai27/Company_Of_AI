// GET: the models added in the app, the model an agent uses when none was chosen, and for every model that lacks a key
// its name in .env. POST { name, url }: add a model, if it passes its check.
import { cantUse } from "@/modules/agent/check";
import {
  addedModels,
  addModel,
  defaultModel,
  missingKey,
} from "@/modules/agent/models";
import { addedId, addedModel, MODELS } from "@/modules/agent/options";
import { owner } from "@/modules/auth/session";

export async function GET() {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const added = await addedModels(me.tenantId);
  const missing = Object.fromEntries(
    [...MODELS.map((m) => m.id), ...added]
      .map((id) => [id, missingKey(id)])
      .filter(([, key]) => key),
  );
  return Response.json({ added, missing, fallback: defaultModel() });
}

export async function POST(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const body = await request.json().catch(() => null);
  const given = {
    name: String(body?.name ?? "").trim(),
    url: String(body?.url ?? "")
      .trim()
      .replace(/\/+$/, ""),
  };
  const model = addedModel(addedId(given));
  if (!model || !URL.canParse(model.url))
    return new Response("Check the address and the model name.", {
      status: 422,
    });

  const key = missingKey(addedId(model));
  const why = key ? `${key} is missing in .env` : await cantUse(model);
  if (why) return new Response(why, { status: 422 });

  await addModel(me, model);
  return Response.json({ id: addedId(model) });
}

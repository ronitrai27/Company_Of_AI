// PUT: save the company's settings. The settings page reads them on the server, so there is no GET.
import { owner } from "@/modules/auth/session";
import { parseSettings } from "@/modules/settings/options";
import { saveSettings } from "@/modules/settings/server";

export async function PUT(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const settings = parseSettings(await request.json().catch(() => null));
  if (!settings) return new Response("invalid settings", { status: 400 });

  await saveSettings(me, settings);
  return new Response(null, { status: 204 });
}

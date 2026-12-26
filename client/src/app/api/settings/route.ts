// PUT: save the company's settings. The settings page reads them on the server, so there is no GET.
import { headers } from "next/headers";
import { auth } from "@/modules/auth/server";
import { parseSettings } from "@/modules/settings/options";
import { saveSettings } from "@/modules/settings/server";

export async function PUT(request: Request) {
  // The tenant comes from the login session only, never from the request
  const session = await auth.api.getSession({ headers: await headers() });
  const tenantId = session?.user.tenantId;
  if (!tenantId) return new Response("not logged in", { status: 401 });

  const settings = parseSettings(await request.json().catch(() => null));
  if (!settings) return new Response("invalid settings", { status: 400 });

  await saveSettings(tenantId, settings);
  return new Response(null, { status: 204 });
}

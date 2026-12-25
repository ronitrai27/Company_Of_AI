// GET: how this company set up its office (null if it never changed anything). PUT: save it.
import { headers } from "next/headers";
import { auth } from "@/modules/auth/server";
import { asTenant } from "@/modules/db/tenant";
import { BACKGROUNDS } from "@/modules/office/backgrounds";
import { ITEMS, SLOTS } from "@/modules/office/decor";

/** The tenant comes from the login session only, never from the request. */
async function tenant() {
  const session = await auth.api.getSession({ headers: await headers() });
  return session?.user.tenantId;
}

/** Only known places, each with something that can stand there. */
function isPlaced(value: unknown): value is Record<string, string | null> {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  return Object.entries(value).every(([id, item]) => {
    const slot = SLOTS.find((s) => s.id === id);
    if (!slot) return false;
    if (item === null) return Boolean(slot.removable);
    return ITEMS[slot.kind].some((i) => i.id === item);
  });
}

export async function GET() {
  const tenantId = await tenant();
  if (!tenantId) return new Response("not logged in", { status: 401 });
  const { rows } = await asTenant(tenantId, (db) =>
    db.query("SELECT placed, background FROM office_settings"),
  );
  return Response.json(rows[0] ?? null);
}

export async function PUT(request: Request) {
  const tenantId = await tenant();
  if (!tenantId) return new Response("not logged in", { status: 401 });

  const { placed, background } = (await request.json().catch(() => null)) ?? {};
  if (!isPlaced(placed) || !BACKGROUNDS.some((b) => b.id === background))
    return new Response("invalid office settings", { status: 400 });

  await asTenant(tenantId, (db) =>
    db.query(
      `INSERT INTO office_settings (tenant_id, placed, background) VALUES ($1, $2, $3)
       ON CONFLICT (tenant_id) DO UPDATE
         SET placed = EXCLUDED.placed, background = EXCLUDED.background, updated_at = now()`,
      [tenantId, placed, background],
    ),
  );
  return new Response(null, { status: 204 });
}

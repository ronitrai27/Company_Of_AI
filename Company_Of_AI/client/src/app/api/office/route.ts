// GET: how this company set up its office (null if it never changed anything). PUT: save it.
import { owner } from "@/modules/auth/session";
import { asTenant } from "@/modules/db/tenant";
import { isBackground } from "@/modules/office/backgrounds";
import { ITEMS, SLOTS } from "@/modules/office/decor";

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
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });
  const { rows } = await asTenant(me.tenantId, (db) =>
    db.query("SELECT placed, background FROM office_settings"),
  );
  return Response.json(rows[0] ?? null);
}

export async function PUT(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const { placed, background } = (await request.json().catch(() => null)) ?? {};
  if (!isPlaced(placed) || !isBackground(background))
    return new Response("invalid office settings", { status: 400 });

  await asTenant(me.tenantId, (db) =>
    db.query(
      `INSERT INTO office_settings (tenant_id, placed, background) VALUES ($1, $2, $3)
       ON CONFLICT (tenant_id) DO UPDATE
         SET placed = EXCLUDED.placed, background = EXCLUDED.background, updated_at = now()`,
      [me.tenantId, placed, background],
    ),
  );
  return new Response(null, { status: 204 });
}

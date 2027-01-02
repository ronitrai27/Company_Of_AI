// For server/policy only: one Vault file as the bytes of a download, so it can be put on an email. It proves who it is with
// POLICY_TOKEN. The file is of the user in whose chat the run works.
import { timingSafeEqual } from "node:crypto";
import { readFile as readText } from "node:fs/promises";
import { z } from "zod";
import { asTenant } from "@/modules/db/tenant";
import { make } from "@/modules/vault/make";
import { readFile } from "@/modules/vault/server";

const Ask = z.object({
  tenant: z.uuid(),
  run: z.uuid(),
  name: z.string().max(80),
});

/** From .env, or the one the policy server made for itself in Docker. */
async function token() {
  if (process.env.POLICY_TOKEN) return process.env.POLICY_TOKEN;
  return (await readText("/token/policy", "utf8").catch(() => "")).trim();
}

const same = (a: string, b: string) =>
  a.length === b.length && timingSafeEqual(Buffer.from(a), Buffer.from(b));

export async function POST(request: Request) {
  const expected = await token();
  const given = request.headers.get("authorization") ?? "";
  if (!expected || !same(given, `Bearer ${expected}`))
    return new Response("not allowed", { status: 401 });
  const ask = Ask.safeParse(await request.json().catch(() => null));
  if (!ask.success) return new Response("bad request", { status: 400 });
  const { tenant, run, name } = ask.data;

  const userId = await asTenant(tenant, async (db) => {
    const { rows } = await db.query<{ user_id: string }>(
      `SELECT s.user_id FROM runs r JOIN sessions s ON s.tenant_id = r.tenant_id AND s.id = r.session_id
        WHERE r.id = $1`,
      [run],
    );
    return rows[0]?.user_id;
  });
  const file = userId && (await readFile({ tenantId: tenant, userId }, name));
  if (!file) return new Response("no such file", { status: 404 });
  const { type, bytes } = await make(file);
  return new Response(bytes, { headers: { "Content-Type": type } });
}

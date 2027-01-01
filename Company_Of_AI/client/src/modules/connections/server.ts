// Server only. Talks to Composio, which keeps the logins of the company's apps: no app password or token
// ever reaches us. Every call names the tenant as Composio's "user", so an account belongs to the
// company, is connected once, and can never be reached by another company.
// This only connects and disconnects. Agents use the apps through server/policy, never through here.
import { z } from "zod";
import { record } from "@/modules/audit/server";
import { type Owner, owner } from "@/modules/auth/session";
import { asTenant } from "@/modules/db/tenant";
import { APPS, type App, type Connection, connectionsFrom } from "./apps";

const API = "https://backend.composio.dev/api/v3.1";
/** Our login setups at Composio carry this name, so setups made by hand are left alone. */
const SETUP = "Aikya";
const LONGEST_WAIT = 20_000;

const Accounts = z.object({
  items: z.array(
    z.object({
      id: z.string(),
      status: z.string(),
      toolkit: z.object({ slug: z.string() }),
      data: z.object({ displayName: z.unknown().optional() }).nullish(),
    }),
  ),
});
const Setups = z.object({
  items: z.array(z.object({ id: z.string(), name: z.string() })),
});
const NewSetup = z.object({ auth_config: z.object({ id: z.string() }) });
const Link = z.object({ redirect_url: z.url({ protocol: /^https$/ }) });

async function composio(
  method: "GET" | "POST" | "DELETE",
  path: string,
  body?: unknown,
) {
  const res = await fetch(`${API}/${path}`, {
    method,
    headers: {
      "x-api-key": process.env.COMPOSIO_API_KEY ?? "",
      "content-type": "application/json",
    },
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(LONGEST_WAIT),
    cache: "no-store",
  });
  if (!res.ok)
    throw new Error(`Composio said ${res.status} to ${method} ${path}`);
  return res.json();
}

const isActive = ({ status }: { status: string }) => status === "ACTIVE";

async function accountsOf(tenantId: string, slug?: string) {
  const query = new URLSearchParams({ user_ids: tenantId, limit: "100" });
  if (slug) query.set("toolkit_slugs", slug);
  const { items } = Accounts.parse(
    await composio("GET", `connected_accounts?${query}`),
  );
  return items;
}

export async function listConnections(tenantId: string): Promise<Connection[]> {
  return connectionsFrom(await accountsOf(tenantId));
}

/** How people log in to this app. Made once per app, then used by every company. */
async function setupFor({ slug, key }: App) {
  const query = new URLSearchParams({ toolkit_slug: slug, limit: "100" });
  const { items } = Setups.parse(
    await composio("GET", `auth_configs?${query}`),
  );
  const existing = items.find((s) => s.name === SETUP);
  if (existing) return existing.id;

  const login = key
    ? { type: "use_custom_auth", authScheme: key }
    : { type: "use_composio_managed_auth" };
  const made = await composio("POST", "auth_configs", {
    toolkit: { slug },
    auth_config: { ...login, name: SETUP, credentials: {} },
  });
  return NewSetup.parse(made).auth_config.id;
}

/** The page where the user logs in to the app. */
export async function loginPage(tenantId: string, app: App) {
  const link = await composio("POST", "connected_accounts/link", {
    auth_config_id: await setupFor(app),
    user_id: tenantId,
    callback_url: new URL(
      `/api/connections/${app.slug}/done`,
      process.env.BETTER_AUTH_URL,
    ).toString(),
  });
  return Link.parse(link).redirect_url;
}

/** Removes the company's accounts of this app, and asks the app to end our access. */
export async function disconnect(me: Owner, { slug }: App) {
  const accounts = await accountsOf(me.tenantId, slug);
  for (const { id } of accounts)
    await composio("DELETE", `connected_accounts/${id}?revoke_on_delete=true`);
  if (accounts.some(isActive))
    await asTenant(me.tenantId, (db) =>
      record(db, me, "app.disconnected", { app: slug }),
    );
}

const LOOKS = 20;

/** Writes a login that has just finished into the audit log. Composio says if it worked, not the browser, and it needs
 * some seconds for that. */
export async function noteConnected(me: Owner, { slug }: App) {
  let accounts = await accountsOf(me.tenantId, slug);
  for (let i = 1; i < LOOKS && !accounts.some(isActive); i++) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    accounts = await accountsOf(me.tenantId, slug);
  }
  await asTenant(me.tenantId, async (db) => {
    for (const { id: account } of accounts.filter(isActive)) {
      const { rowCount } = await db.query(
        "SELECT 1 FROM audit_log WHERE action = 'app.connected' AND detail->>'account' = $1",
        [account],
      );
      if (!rowCount)
        await record(db, me, "app.connected", { app: slug, account });
    }
  });
}

/** Runs one request for the logged-in company. */
export async function answer(run: (me: Owner) => Promise<Response>) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });
  if (!process.env.COMPOSIO_API_KEY)
    return new Response("COMPOSIO_API_KEY is not set", { status: 503 });
  try {
    return await run(me);
  } catch (error) {
    console.error("connections:", error);
    return new Response("Composio can't be reached", { status: 502 });
  }
}

export const findApp = (slug: string) => APPS.find((a) => a.slug === slug);

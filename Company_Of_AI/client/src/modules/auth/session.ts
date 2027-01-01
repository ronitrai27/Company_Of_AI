// Server only. The one place that says who is asking. Every page and route that touches a company's data starts here.
import { headers } from "next/headers";
import { auth } from "./server";

export type Owner = { tenantId: string; userId: string };

/** Null: not logged in. Comes from the login session only, never from the request. */
export async function owner(): Promise<Owner | null> {
  const session = await auth.api.getSession({ headers: await headers() });
  const { tenantId, memberId } = session?.user ?? {};
  return tenantId && memberId ? { tenantId, userId: memberId } : null;
}

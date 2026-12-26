import type { Metadata } from "next";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { auth } from "@/modules/auth/server";
import SettingsPage from "@/modules/settings/SettingsPage";
import { loadSettings } from "@/modules/settings/server";

export const metadata: Metadata = { title: "Settings" };

export default async function Page() {
  const session = await auth.api.getSession({ headers: await headers() });
  const tenantId = session?.user.tenantId;
  if (!tenantId) redirect("/auth");
  return <SettingsPage stored={await loadSettings(tenantId)} />;
}

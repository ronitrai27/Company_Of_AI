import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { owner } from "@/modules/auth/session";
import SettingsPage from "@/modules/settings/SettingsPage";
import { loadSettings } from "@/modules/settings/server";

export const metadata: Metadata = { title: "Settings" };

export default async function Page() {
  const me = await owner();
  if (!me) redirect("/auth");
  return <SettingsPage stored={await loadSettings(me.tenantId)} />;
}

import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { owner } from "@/modules/auth/session";
import Office from "@/modules/office/Office";
import { hasCompanyInfo } from "@/modules/vault/server";

export const metadata: Metadata = { title: "Home" };

export default async function HomePage() {
  const me = await owner();
  if (!me) redirect("/auth");
  return (
    <Office user={me.userId} askAboutCompany={!(await hasCompanyInfo(me))} />
  );
}

import type { Metadata } from "next";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import AuditPage from "@/modules/audit/AuditPage";
import { auth } from "@/modules/auth/server";

export const metadata: Metadata = { title: "Audit log" };

export default async function Page() {
  const session = await auth.api.getSession({ headers: await headers() });
  if (!session) redirect("/auth");
  const { id, image } = session.user;
  return <AuditPage user={{ id, image }} />;
}

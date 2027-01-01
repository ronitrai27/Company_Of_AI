import { headers } from "next/headers";
import { redirect } from "next/navigation";
import EnterOffice from "@/modules/auth/EnterOffice";
import { welcomeMessage } from "@/modules/auth/flow";
import { auth } from "@/modules/auth/server";

/** Every login ends here: check it really worked, say so, then open the office. */
export default async function AuthCallback({
  searchParams,
}: PageProps<"/auth/callback">) {
  const session = await auth.api.getSession({ headers: await headers() });
  if (!session) redirect("/auth?error=no_session");

  const { from } = await searchParams;
  return (
    <main className="grid min-h-dvh place-items-center bg-[#17131f]">
      <EnterOffice message={welcomeMessage(from)} />
    </main>
  );
}

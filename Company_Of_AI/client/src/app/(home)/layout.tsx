import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";
import ActivityPanel from "@/modules/activity/ActivityPanel";
import { LiveBadge } from "@/modules/activity/LiveBadge";
import { auth } from "@/modules/auth/server";
import Header from "@/modules/shell/Header";
import ScreenTooSmall from "@/modules/shell/ScreenTooSmall";
import Sidebar from "@/modules/shell/Sidebar";
import { CallBar } from "@/modules/voice/CallBar";

/** Every page inside the app: sidebar, breadcrumbs, then the page. Only for people who are logged in. */
export default async function AppLayout({ children }: LayoutProps<"/">) {
  const session = await auth.api.getSession({ headers: await headers() });
  if (!session) redirect("/auth");

  const { id, name, email, image, isAnonymous } = session.user;
  const startOpen = (await cookies()).get("sidebar")?.value !== "closed";

  return (
    <>
      <ScreenTooSmall />
      <div className="hidden h-dvh overflow-hidden bg-white font-sans min-[1200px]:flex">
        <Sidebar
          user={{ id, name, email, image, guest: Boolean(isAnonymous) }}
          startOpen={startOpen}
        />
        {/* The header floats, so the office can use the space under it. Other pages start below it. */}
        <div className="relative min-w-0 flex-1">
          <Header />
          <main className="relative h-full overflow-y-auto pt-14">
            {children}
          </main>
          <ActivityPanel />
          <LiveBadge />
          <CallBar />
        </div>
      </div>
    </>
  );
}

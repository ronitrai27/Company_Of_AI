import type { Metadata } from "next";
import { headers } from "next/headers";
import Image from "next/image";
import { redirect } from "next/navigation";
import AuthForm, { type Door } from "@/modules/auth/AuthForm";
import { callbackUrl } from "@/modules/auth/flow";
import { getOwner, isLocal } from "@/modules/auth/owner";
import { auth } from "@/modules/auth/server";
import sunset from "@/modules/auth/sunset.webp";

export const metadata: Metadata = {
  title: "Open your office",
  referrer: "no-referrer", // the setup code can be in the address
};

export default async function AuthPage({ searchParams }: PageProps<"/auth">) {
  const { error, code, out } = await searchParams;
  const session = await auth.api.getSession({ headers: await headers() });
  if (session) redirect(callbackUrl("session"));

  return (
    <main className="relative isolate flex min-h-dvh flex-col bg-[#17131f] font-sans text-white scheme-dark lg:items-center lg:justify-center lg:py-6">
      {/* Phones: a strip above the form. Desktop: the whole window, with the computer behind the
          glass half of the card (both are sized from the window, so they stay lined up). */}
      <div className="relative -z-10 h-[34dvh] min-h-52 w-full shrink-0 lg:fixed lg:inset-0 lg:h-auto">
        <Image
          src={sunset}
          alt=""
          fill
          preload
          fetchPriority="high"
          placeholder="blur"
          className="object-cover object-right lg:object-[60%_50%]"
        />
      </div>

      <div className="-mt-8 flex flex-1 flex-col overflow-hidden rounded-t-[32px] lg:mt-0 lg:min-h-[85dvh] lg:w-[86vw] xl:w-[73vw] lg:flex-none lg:flex-row lg:rounded-[40px] lg:ring-1 lg:ring-white/30">
        <section className="flex flex-1 flex-col bg-[#17131f] px-6 pt-8 pb-10 sm:px-10 lg:flex-none lg:basis-[45%] lg:bg-[#17131f]/92 lg:px-[clamp(2rem,5.5vw,7rem)] lg:pt-[clamp(1.75rem,5.5dvh,3.5rem)] lg:pb-[clamp(1.5rem,4.5dvh,3rem)] lg:backdrop-blur-xl">
          <AuthForm
            door={await findDoor(code?.toString())}
            error={error?.toString()}
            loggedOut={Boolean(out)}
          />
        </section>
      </div>
    </main>
  );
}

async function findDoor(code = ""): Promise<Door> {
  const owner = await getOwner();
  if (owner?.password) return { mode: "login", name: owner.name };
  if (owner && isLocal()) return { mode: "open", name: owner.name };
  return { mode: "setup", onServer: !isLocal(), code };
}

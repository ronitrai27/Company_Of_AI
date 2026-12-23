import type { Metadata } from "next";
import Image from "next/image";
import AuthForm from "@/modules/auth/AuthForm";
import sunset from "@/modules/auth/sunset.webp";

export const metadata: Metadata = {
  title: "Sign up or log in",
};

export default async function AuthPage({ searchParams }: PageProps<"/auth">) {
  const { error } = await searchParams;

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
          quality={90}
          sizes="(min-width: 1024px) max(100vw, 178vh), 178vw"
          className="object-cover object-right lg:object-[60%_50%]"
        />
      </div>

      <div className="-mt-8 flex flex-1 flex-col overflow-hidden rounded-t-[32px] lg:mt-0 lg:min-h-[85dvh] lg:w-[86vw] xl:w-[73vw] lg:flex-none lg:flex-row lg:rounded-[40px] lg:ring-1 lg:ring-white/30">
        <section className="flex flex-1 flex-col bg-[#17131f] px-6 pt-8 pb-10 sm:px-10 lg:flex-none lg:basis-[45%] lg:bg-[#17131f]/92 lg:px-[clamp(2rem,5.5vw,7rem)] lg:pt-[clamp(1.75rem,5.5dvh,3.5rem)] lg:pb-[clamp(1.5rem,4.5dvh,3rem)] lg:backdrop-blur-xl">
          <AuthForm error={error?.toString()} />
        </section>
      </div>
    </main>
  );
}

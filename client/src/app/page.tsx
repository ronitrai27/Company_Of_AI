import Office from "@/modules/office/Office";

export default function Home() {
  return (
    <main className="h-dvh w-full bg-[radial-gradient(ellipse_at_top,#ffffff_0%,#eef1f5_70%)]">
      <div className="pointer-events-none absolute left-8 top-6 z-10">
        <h1 className="text-3xl font-semibold tracking-tight text-zinc-900">
          Your office
        </h1>
        <p className="mt-1 text-zinc-500">
          A place for your crew and your work.
        </p>
      </div>
      <Office />
    </main>
  );
}

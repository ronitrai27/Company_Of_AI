import Link from "next/link";
import { AikyaLogo } from "@/modules/brand/AikyaMark";

export default function NotFound() {
  return (
    <div className="flex h-dvh flex-col items-center justify-center gap-4 bg-white p-8 text-center font-sans">
      <AikyaLogo className="mb-4 text-xl text-neutral-900" />
      <h1 className="text-lg font-semibold text-neutral-900">Page not found</h1>
      <p className="max-w-sm text-sm text-balance text-neutral-600">
        This page is not in your office.
      </p>
      <Link
        href="/home"
        className="mt-2 inline-flex h-9 items-center rounded-lg border border-neutral-300 px-4 text-sm font-medium text-neutral-900 hover:bg-neutral-100"
      >
        Back to office
      </Link>
    </div>
  );
}

"use client";

/** Shown in the content area when a page breaks. The sidebar keeps working. */
export default function PageError({ retry }: { retry: () => void }) {
  return (
    <div className="grid h-full place-content-center justify-items-center gap-4 p-6 text-center">
      <p className="text-sm text-neutral-600">
        This page didn't load. Check your connection and try again.
      </p>
      <button
        type="button"
        onClick={retry}
        className="h-9 cursor-pointer rounded-lg border border-neutral-300 px-4 text-sm font-medium text-neutral-900 hover:bg-neutral-100"
      >
        Try again
      </button>
    </div>
  );
}

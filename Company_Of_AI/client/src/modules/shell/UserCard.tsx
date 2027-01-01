"use client";

import { Loader2, LogOut } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { authClient } from "@/modules/auth/client";
import { LOGGED_OUT } from "@/modules/auth/flow";
import Avatar from "./Avatar";

export type ShellUser = {
  id: string;
  name: string;
  email: string;
  image?: string | null;
  guest: boolean;
};

const focusRing =
  "outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

/** Who is logged in. Clicking it opens a small popover to log out. */
export default function UserCard({ user }: { user: ShellUser }) {
  // A guest's email is made up by the server, so they are not shown it
  const detail = user.guest ? "Not signed up yet" : user.email;
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    const onEscape = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      card.current?.focus();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", onEscape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", onEscape);
    };
  }, [open]);

  async function logOut() {
    setBusy(true);
    const result = await authClient.signOut().catch(() => null);
    // A full page load, so nothing of this login stays in memory
    if (result && !result.error) return window.location.assign(LOGGED_OUT);
    setBusy(false);
    toast.error("Couldn't log out. Try again.");
  }

  return (
    <div ref={box}>
      {open && (
        // fixed, because the sidebar cuts off what is wider than its rail
        <div
          id="user-popover"
          className="fixed bottom-19 left-3 z-40 w-58 rounded-xl border border-neutral-300 bg-white p-1 shadow-[0_12px_32px_rgba(0,0,0,0.12)] transition duration-150 ease-out motion-reduce:transition-none starting:translate-y-1 starting:opacity-0"
        >
          <button
            type="button"
            onClick={logOut}
            disabled={busy}
            className={`flex h-10 w-full cursor-pointer items-center gap-2.5 rounded-lg px-2.5 text-sm font-medium text-neutral-900 transition-colors hover:bg-neutral-100 disabled:cursor-wait ${focusRing}`}
          >
            {busy ? (
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
            ) : (
              <LogOut className="size-4" aria-hidden="true" />
            )}
            Log out
          </button>
        </div>
      )}
      <button
        ref={card}
        type="button"
        title={`${user.name}, ${detail}`}
        aria-expanded={open}
        aria-controls={open ? "user-popover" : undefined}
        onClick={() => setOpen(!open)}
        className={`flex w-full cursor-pointer items-center gap-3 rounded-xl border border-neutral-300 bg-white p-2 text-left transition-colors hover:border-neutral-400 rail:-mx-0.5 rail:w-auto rail:justify-center rail:p-0.5 ${focusRing}`}
      >
        <Avatar id={user.id} image={user.image} />
        <span className="min-w-0 flex-1 rail:sr-only">
          <span className="block truncate text-sm font-medium text-neutral-900">
            {user.name}
          </span>
          <span className="block truncate text-xs text-neutral-600">
            {detail}
          </span>
        </span>
        <LogOut
          className="mr-1 size-4 shrink-0 text-neutral-600 rail:hidden"
          aria-hidden="true"
        />
      </button>
    </div>
  );
}

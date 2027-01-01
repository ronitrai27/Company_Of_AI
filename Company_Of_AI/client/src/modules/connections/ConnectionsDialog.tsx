"use client";

// "Connect your apps": the logos drift over a calm lake, and below them every app with its button.
// An account is connected once, for the whole company.
import { Search, X } from "lucide-react";
import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import { AikyaMark } from "@/modules/brand/AikyaMark";
import { Picture } from "@/modules/shell/Picture";
import { AppRow } from "./AppRow";
import { APPS, type App, logoOf } from "./apps";
import { DialogToaster } from "./ConnectedToast";
import styles from "./connections.module.css";
import { searchByName } from "./search";
import { useConnections } from "./store";

const HALF = Math.ceil(APPS.length / 2);

export function ConnectionsDialog({ onClose }: { onClose: () => void }) {
  const { connections, busy, connecting, problem, load, connect, disconnect } =
    useConnections();
  const connected = connections?.filter((c) => c.state === "connected").length;

  const dialog = useRef<HTMLDialogElement>(null);
  const search = useRef<HTMLInputElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
    search.current?.focus();
    load();
  }, [load]);

  const [typed, setTyped] = useState("");
  const found = searchByName(APPS, typed);

  return (
    <dialog
      ref={dialog}
      aria-labelledby="connections-title"
      onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && onClose()}
      onKeyDown={(e) => e.key === "Escape" && e.stopPropagation()} // Escape also leaves full view
      className="m-auto w-190 max-w-[calc(100%-2rem)] overflow-hidden rounded-[28px] bg-white p-0 text-neutral-900 shadow-[0_24px_70px_rgba(0,0,0,0.22)] transition duration-200 backdrop:bg-neutral-900/30 backdrop:backdrop-blur-[2px] motion-reduce:transition-none starting:translate-y-2 starting:scale-[0.97] starting:opacity-0"
    >
      {/* a fixed height, so the dialog doesn't jump while searching */}
      <div className="flex h-[min(48.5rem,86vh)] flex-col">
        <div className="relative flex h-40 shrink-0 flex-col justify-center gap-3 overflow-hidden">
          <Picture src="/backgrounds/lake.webp" fill className="object-cover" />
          <Marquee apps={APPS.slice(0, HALF)} />
          <Marquee apps={APPS.slice(HALF)} reverse />
          <button
            type="button"
            aria-label="Close"
            title="Close"
            onClick={onClose}
            className="absolute top-4 right-4 grid size-9 cursor-pointer place-items-center rounded-full bg-white text-neutral-900 shadow-md shadow-black/10 outline-none transition-colors hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        </div>

        <header className="flex shrink-0 items-center justify-between gap-6 border-b border-neutral-300 px-7 pt-5 pb-4">
          <div>
            <h2
              id="connections-title"
              className="text-xl font-semibold tracking-tight"
            >
              Connect your apps
            </h2>
            <p className="mt-0.5 text-sm text-neutral-600">
              {connected
                ? `${connected} of ${APPS.length} connected, for your whole company.`
                : "Connect an account once, for your whole company."}
            </p>
          </div>
          <label className="flex h-9 w-52 shrink-0 items-center gap-2 rounded-xl border border-neutral-300 px-3 transition-colors focus-within:border-neutral-900">
            <Search
              className="size-4 shrink-0 text-neutral-600"
              aria-hidden="true"
            />
            <input
              ref={search}
              type="text"
              aria-label="Search apps"
              placeholder="Search apps"
              autoComplete="off"
              spellCheck={false}
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              onKeyDown={(e) => {
                if (e.key !== "Escape" || !typed) return;
                e.preventDefault(); // the first Escape clears the search, the next one closes the dialog
                setTyped("");
              }}
              className="w-full min-w-0 bg-transparent text-sm outline-none placeholder:text-neutral-600"
            />
          </label>
        </header>

        {problem && (
          <p
            role="alert"
            className="flex shrink-0 items-center justify-between gap-4 border-b border-neutral-300 bg-red-50 px-7 py-2.5 text-sm text-red-700"
          >
            {problem}
            <button
              type="button"
              onClick={load}
              className="cursor-pointer rounded font-medium underline outline-none focus-visible:ring-2 focus-visible:ring-neutral-900"
            >
              Try again
            </button>
          </p>
        )}

        <div
          className="relative min-h-0 flex-1 overflow-y-auto px-7 py-2"
          aria-busy={!connections && !problem}
        >
          {!connections && !problem && (
            <output className="aikya-loading absolute inset-0 grid place-items-center">
              <span className="sr-only">Loading your apps</span>
              <AikyaMark className="size-12 overflow-visible" />
            </output>
          )}
          <ul
            className={`grid gap-x-10 sm:grid-cols-2 ${connections ? "" : "invisible"}`}
          >
            {found.map((app) => (
              <AppRow
                key={app.slug}
                app={app}
                connection={connections?.find((c) => c.slug === app.slug)}
                busy={busy === app.slug}
                connecting={connecting.includes(app.slug)}
                disabled={Boolean(busy)}
                onConnect={() => connect(app)}
                onDisconnect={() => disconnect(app)}
              />
            ))}
          </ul>
          {found.length === 0 && (
            <output className="block py-10 text-center text-sm text-neutral-600">
              No app matches your search.
            </output>
          )}
        </div>
      </div>
      <DialogToaster />
    </dialog>
  );
}

/** One endless row of logos. Only decoration, so screen readers skip it. */
function Marquee({ apps, reverse }: { apps: App[]; reverse?: boolean }) {
  return (
    <div className={styles.marquee} aria-hidden="true">
      <div className={styles.track} data-reverse={reverse}>
        {/* an even number of copies: the row moves by half of itself, then starts again unseen */}
        {["a", "b", "c", "d"].map((copy) =>
          apps.map((app) => (
            <span
              key={copy + app.slug}
              className="mr-4 grid size-13 place-items-center rounded-2xl bg-white shadow-md shadow-black/10"
            >
              <Image
                src={logoOf(app)}
                alt=""
                width={28}
                height={28}
                unoptimized
                className="size-7 object-contain"
              />
            </span>
          )),
        )}
      </div>
    </div>
  );
}

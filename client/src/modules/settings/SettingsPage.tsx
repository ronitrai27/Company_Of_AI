"use client";
// Settings for the whole company: how agents work with you, what they may spend, how they recover
// from mistakes and what needs your yes. The panels are in panels.tsx, the rules in options.ts.

import { Loader2 } from "lucide-react";
import { type KeyboardEvent, useEffect, useState } from "react";
import { toast } from "sonner";
import {
  cleanSites,
  DEFAULTS,
  type Problems,
  problemsOf,
  type Settings,
} from "./options";
import { Budgets, General, Permissions, Reliability } from "./panels";
import { currentZone } from "./times";

const TABS = [
  {
    id: "general",
    label: "General",
    Panel: General,
    keys: ["timeZone", "quietFrom", "quietTo"],
  },
  {
    id: "budgets",
    label: "Budgets",
    Panel: Budgets,
    keys: ["monthlyUsd", "dailyUsd", "warnAt", "computerMinutes"],
  },
  {
    id: "reliability",
    label: "Reliability",
    Panel: Reliability,
    keys: ["retries", "fixRounds"],
  },
  {
    id: "permissions",
    label: "Permissions",
    Panel: Permissions,
    keys: ["blockedSites"],
  },
] satisfies {
  id: string;
  label: string;
  Panel: unknown;
  /** the fields on this tab that can be wrong */
  keys: (keyof Settings)[];
}[];

const ring = "outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

export default function SettingsPage({ stored }: { stored: Settings | null }) {
  const [saved, setSaved] = useState(() => {
    const start = stored ?? DEFAULTS;
    return { ...start, timeZone: currentZone(start.timeZone) };
  });
  const [form, setForm] = useState(saved);
  const [tab, setTab] = useState(0);
  const [busy, setBusy] = useState(false);

  // Nothing saved yet: start from this computer's time zone, which the server can't know
  useEffect(() => {
    if (stored) return;
    const timeZone = currentZone(
      Intl.DateTimeFormat().resolvedOptions().timeZone,
    );
    setSaved((s) => ({ ...s, timeZone }));
    setForm((f) => ({ ...f, timeZone }));
  }, [stored]);

  const problems: Problems = problemsOf(form);
  const wrong = Object.keys(problems).length > 0;
  const dirty = (Object.keys(saved) as (keyof Settings)[]).some((key) =>
    key === "blockedSites"
      ? form[key].join("\n") !== saved[key].join("\n")
      : !Object.is(form[key], saved[key]),
  );

  // closing or reloading the tab would lose the changes
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const save = async () => {
    setBusy(true);
    const next = { ...form, blockedSites: cleanSites(form.blockedSites) };
    const res = await fetch("/api/settings", {
      method: "PUT",
      body: JSON.stringify(next),
    }).catch(() => null);
    setBusy(false);
    if (!res?.ok) {
      toast.error("Couldn't save. Try again.");
      return;
    }
    setSaved(next);
    setForm(next);
    toast.success("Settings saved.");
  };

  const onTabKey = (e: KeyboardEvent<HTMLButtonElement>) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    const next = (tab + step + TABS.length) % TABS.length;
    setTab(next);
    document.getElementById(`tab-${TABS[next].id}`)?.focus();
  };

  const { id, Panel } = TABS[tab];

  // pr-12 above and below the panel is its px-10 plus the 8px scrollbar, so everything lines up
  return (
    <div className="flex h-full flex-col">
      <header className="relative z-10 shrink-0 border-b border-neutral-300 pr-12 pl-10">
        <div className="pt-6">
          <h1 className="text-[28px] leading-tight font-semibold tracking-tight text-neutral-900">
            Settings
          </h1>
          <p className="mt-2 text-sm text-neutral-600">
            Limits and permissions for every agent in your company.
          </p>
          <div role="tablist" aria-label="Settings" className="mt-6 flex gap-7">
            {TABS.map((t, i) => (
              <button
                key={t.id}
                id={`tab-${t.id}`}
                type="button"
                role="tab"
                aria-selected={i === tab}
                aria-controls="settings-panel"
                tabIndex={i === tab ? 0 : -1}
                onClick={() => setTab(i)}
                onKeyDown={onTabKey}
                className={`-mb-px flex cursor-pointer items-center gap-2 rounded-t border-b-2 pb-3 text-sm font-medium transition-colors ${ring} ${
                  i === tab
                    ? "border-neutral-900 text-neutral-900"
                    : "border-transparent text-neutral-600 hover:text-neutral-900"
                }`}
              >
                {t.label}
                {t.keys.some((key) => problems[key]) && (
                  <span className="size-1.5 rounded-full bg-red-500">
                    <span className="sr-only">Something to fix</span>
                  </span>
                )}
              </button>
            ))}
          </div>
        </div>
      </header>

      <div
        key={id}
        id="settings-panel"
        role="tabpanel"
        aria-labelledby={`tab-${id}`}
        className="min-h-0 flex-1 overflow-y-auto px-10 [scrollbar-gutter:stable]"
      >
        <div className="pb-10">
          <Panel
            settings={form}
            problems={problems}
            change={(part) => setForm((f) => ({ ...f, ...part }))}
          />
        </div>
      </div>

      {dirty && (
        <footer className="shrink-0 border-t border-neutral-300 bg-white py-4 pr-12 pl-10">
          <div className="flex items-center justify-end gap-2">
            <output
              className={`mr-auto text-sm ${wrong ? "text-red-600" : "text-neutral-600"}`}
            >
              {wrong
                ? "Fix the fields marked in red to save."
                : "You have unsaved changes."}
            </output>
            <button
              type="button"
              onClick={() => setForm(saved)}
              disabled={busy}
              className={`h-10 cursor-pointer rounded-xl border border-neutral-300 px-4 text-sm font-medium text-neutral-900 transition-colors hover:bg-neutral-100 disabled:opacity-50 ${ring}`}
            >
              Discard
            </button>
            <button
              type="button"
              onClick={save}
              disabled={wrong || busy}
              className={`flex h-10 cursor-pointer items-center gap-2 rounded-xl bg-neutral-900 px-5 text-sm font-medium text-white transition-colors hover:bg-neutral-700 disabled:cursor-default disabled:bg-neutral-200 disabled:text-neutral-600 ${ring}`}
            >
              {busy && (
                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
              )}
              Save changes
            </button>
          </div>
        </footer>
      )}
    </div>
  );
}

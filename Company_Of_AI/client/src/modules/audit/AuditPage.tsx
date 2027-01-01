"use client";
// The audit log: what agents and you did that matters, newest first. Nobody can edit it, so there is only looking,
// filtering and exporting. What is written down: server/policy/src/db.rs and record() in server.ts.

import {
  ArrowUp,
  CalendarDays,
  Download,
  Loader2,
  Search,
  ShieldAlert,
  ShieldCheck,
  Users,
} from "lucide-react";
import Image from "next/image";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNow } from "@/modules/activity/useNow";
import { Dropdown } from "@/modules/agent/Dropdown";
import { useAgentSettings } from "@/modules/agent/useAgentSettings";
import Avatar from "@/modules/shell/Avatar";
import { AuditRow } from "./AuditRow";
import { type Entry, type EntryType, TYPES } from "./entry";
import { byDay, SINCE, type Since, startOf } from "./times";

type Answer = {
  entries: Entry[];
  more: boolean;
  counts?: Partial<Record<EntryType, number>>;
  brokenAt?: number | null;
};

const LOOK_AGAIN_MS = 15_000;
const ANYONE = "anyone";
const ring = "outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";
const button = `flex h-9 cursor-pointer items-center gap-2 rounded-md border border-neutral-300 bg-white px-3 text-[13px] font-medium text-neutral-900 shadow-xs transition-colors hover:bg-neutral-100 disabled:cursor-default disabled:opacity-50 ${ring}`;

export default function AuditPage({
  user,
}: {
  user: { id: string; image?: string | null };
}) {
  const [typed, setTyped] = useState("");
  const [q, setQ] = useState(""); // what we search for: `typed`, a moment later
  const [who, setWho] = useState(ANYONE);
  const [since, setSince] = useState<Since>("any");
  const [type, setType] = useState<EntryType | null>(null);

  const [page, setPage] = useState<Answer | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false); // loading older ones
  const [news, setNews] = useState({ n: 0, more: false });
  const { team } = useAgentSettings();
  const now = useNow(true, 30_000);

  useEffect(() => {
    const wait = setTimeout(() => setQ(typed.trim()), 250);
    return () => clearTimeout(wait);
  }, [typed]);

  const address = useCallback(
    (extra: Record<string, string> = {}) => {
      const query = new URLSearchParams(extra);
      if (q) query.set("q", q);
      if (who !== ANYONE) query.set("who", who);
      if (type) query.set("type", type);
      const from = startOf(since);
      if (from) query.set("from", from);
      return `/api/audit?${query}`;
    },
    [q, who, type, since],
  );

  const latest = useRef(0); // an answer to an older question is thrown away
  const load = useCallback(async () => {
    const mine = ++latest.current;
    const answer = await ask(address());
    if (mine !== latest.current) return;
    setFailed(!answer);
    setNews({ n: 0, more: false });
    if (answer) setPage(answer);
  }, [address]);
  useEffect(() => {
    load();
  }, [load]);

  const newest = page?.entries[0]?.seq ?? 0;
  useEffect(() => {
    if (!page) return;
    const look = async () => {
      if (document.hidden) return;
      const mine = latest.current;
      const answer = await ask(address({ after: String(newest) }));
      if (answer && mine === latest.current)
        setNews({ n: answer.entries.length, more: answer.more });
    };
    const timer = setInterval(look, LOOK_AGAIN_MS);
    return () => clearInterval(timer);
  }, [page, newest, address]);

  const older = async () => {
    if (!page) return;
    const mine = latest.current;
    const last = page.entries[page.entries.length - 1].seq;
    setBusy(true);
    const answer = await ask(address({ before: String(last) }));
    setBusy(false);
    if (mine !== latest.current) return;
    setFailed(!answer);
    if (answer)
      setPage({
        ...page,
        entries: [...page.entries, ...answer.entries],
        more: answer.more,
      });
  };

  const search = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = (e.target as HTMLElement).closest?.(
        "input, textarea, [contenteditable], dialog",
      );
      if (e.key !== "/" || typing || e.ctrlKey || e.metaKey || e.altKey) return;
      e.preventDefault();
      search.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const people = [
    {
      id: ANYONE,
      name: "Anyone",
      icon: <Users className="size-4 text-neutral-600" aria-hidden="true" />,
    },
    {
      id: "you",
      name: "You",
      icon: <Avatar {...user} className="size-5 rounded-full" />,
    },
    ...team.map((a) => ({
      id: a.id as string,
      name: a.name,
      icon: (
        <Image
          src={`/agents/${a.id}.webp`}
          alt=""
          width={40}
          height={40}
          unoptimized
          className="size-5 rounded-full object-contain"
          style={{ backgroundColor: `${a.color}38` }}
        />
      ),
    })),
  ];
  const filtered = Boolean(q || type || who !== ANYONE || since !== "any");

  // Only the list scrolls. pr-12 above it is its px-10 plus the 8px scrollbar, so everything lines up
  return (
    <div className="flex h-full flex-col">
      <div className="shrink-0 pr-12 pl-10">
        <header className="flex items-end justify-between gap-6 border-b border-neutral-300 pt-6 pb-5">
          <div>
            <h1 className="text-[28px] leading-tight font-semibold tracking-tight text-neutral-900">
              Audit log
            </h1>
            <p className="mt-2 text-sm text-neutral-600">
              What your agents and you did. Entries can't be edited or removed.
            </p>
          </div>
          <div className="flex items-center gap-4">
            {page?.brokenAt === null && (
              <p
                title="Every entry is sealed with the one before it, and all seals fit."
                className="flex items-center gap-1.5 text-[13px] text-neutral-600"
              >
                <ShieldCheck
                  className="size-4 text-emerald-700"
                  aria-hidden="true"
                />
                Log is intact
              </p>
            )}
            <a
              href={address({ format: "csv" })}
              download
              title="Everything that fits your filters, as a CSV file"
              className={button}
            >
              <Download className="size-4" aria-hidden="true" />
              Export
            </a>
          </div>
        </header>

        {page?.brokenAt && (
          <p
            role="alert"
            className="mt-5 flex items-center gap-2 rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700"
          >
            <ShieldAlert className="size-4 shrink-0" aria-hidden="true" />
            Someone changed or removed entries directly in the database. The
            first one is entry {page.brokenAt}.
          </p>
        )}

        <div className="mt-5 flex gap-2">
          <label className="flex h-9 w-80 cursor-text items-center gap-2 rounded-md border border-neutral-300 bg-white px-3 transition-colors focus-within:border-neutral-900">
            <Search className="size-4 text-neutral-600" aria-hidden="true" />
            <input
              ref={search}
              type="text"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              onKeyDown={(e) => e.key === "Escape" && setTyped("")}
              placeholder="Agent, action, app or setting"
              aria-label="Search the audit log"
              autoComplete="off"
              spellCheck={false}
              className="w-full min-w-0 bg-transparent text-[13px] text-neutral-900 outline-none placeholder:text-neutral-600"
            />
            <kbd className="rounded border border-neutral-300 px-1.5 font-sans text-xs text-neutral-600">
              /
            </kbd>
          </label>
          <div className="flex w-44">
            <Dropdown
              id="audit-who"
              aria={{ "aria-label": "Who" }}
              value={who}
              onChange={setWho}
              options={people}
              corners="rounded-md"
            />
          </div>
          <div className="flex w-44">
            <Dropdown
              id="audit-since"
              aria={{ "aria-label": "When" }}
              value={since}
              onChange={(id) => setSince(id as Since)}
              options={SINCE.map((o) => ({
                ...o,
                icon: (
                  <CalendarDays
                    className="size-4 text-neutral-600"
                    aria-hidden="true"
                  />
                ),
              }))}
              corners="rounded-md"
            />
          </div>
        </div>

        <div className="mt-3 flex gap-2">
          {(Object.keys(TYPES) as EntryType[]).map((id) => (
            <button
              key={id}
              type="button"
              aria-pressed={type === id}
              onClick={() => setType(type === id ? null : id)}
              className={`flex h-8 cursor-pointer items-center gap-1.5 rounded-full border px-3 text-[13px] font-medium transition-colors ${ring} ${
                type === id
                  ? "border-neutral-900 bg-neutral-900 text-white"
                  : "border-neutral-300 bg-white text-neutral-900 hover:bg-neutral-100"
              }`}
            >
              {TYPES[id]}
              <span
                className={`text-xs tabular-nums ${type === id ? "text-white" : "text-neutral-600"}`}
              >
                {page?.counts?.[id] ?? 0}
              </span>
            </button>
          ))}
        </div>

        {failed && (
          <p
            role="alert"
            className="mt-5 flex items-center justify-between rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700"
          >
            The audit log can't be loaded right now.
            <button
              type="button"
              onClick={load}
              className={`cursor-pointer rounded font-medium underline ${ring}`}
            >
              Try again
            </button>
          </p>
        )}

        <div
          className="mt-5 flex justify-center empty:hidden"
          aria-live="polite"
        >
          {news.n > 0 && (
            <button type="button" onClick={load} className={button}>
              <ArrowUp className="size-4" aria-hidden="true" />
              Show {news.n}
              {news.more && "+"} new {news.n === 1 ? "entry" : "entries"}
            </button>
          )}
        </div>
      </div>

      <div className="mt-5 min-h-0 flex-1 overflow-y-auto px-10 pb-10 [scrollbar-gutter:stable]">
        {!page && !failed && (
          <output className="mt-20 grid place-items-center">
            <Loader2 className="size-5 animate-spin text-neutral-600" />
            <span className="sr-only">Loading the audit log</span>
          </output>
        )}

        {page && (
          <div className="rounded-md border border-neutral-300 px-6 pt-5 pb-3">
            {page.entries.length === 0 && (
              <p className="py-14 text-center text-sm text-neutral-600">
                {filtered
                  ? "Nothing fits these filters."
                  : "Important actions by your agents and you will be listed here."}
              </p>
            )}
            {byDay(page.entries, now).map(({ day, entries }) => (
              <section key={day} className="mb-4">
                <h2 className="mb-1 text-[13px] text-neutral-600">{day}</h2>
                <ol>
                  {entries.map((entry, i) => (
                    <AuditRow
                      key={entry.seq}
                      entry={entry}
                      user={user}
                      now={now}
                      last={i === entries.length - 1}
                    />
                  ))}
                </ol>
              </section>
            ))}
            {page.more && (
              <div className="mb-3 flex justify-center">
                <button
                  type="button"
                  onClick={older}
                  disabled={busy}
                  className={button}
                >
                  {busy && (
                    <Loader2
                      className="size-4 animate-spin"
                      aria-hidden="true"
                    />
                  )}
                  Show older
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

async function ask(url: string): Promise<Answer | null> {
  const res = await fetch(url).catch(() => null);
  return res?.ok ? res.json() : null;
}

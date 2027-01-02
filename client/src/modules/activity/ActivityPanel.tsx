"use client";

// The side panel: everything one agent does, live, and a box to write or speak to it. Config opens the agent's
// settings over it. It slides over the page: the office never changes size.
import {
  Loader2,
  MessageCircle,
  SlidersHorizontal,
  SquarePen,
  X,
} from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { AgentSheet } from "@/modules/agent/AgentSheet";
import { Dropdown } from "@/modules/agent/Dropdown";
import { useAgentSettings } from "@/modules/agent/useAgentSettings";
import { type AgentId, MANAGER, SOON } from "@/modules/office/agents";
import { useFullView } from "@/modules/shell/store";
import { AgentRow } from "./AgentRow";
import { Composer } from "./Composer";
import { Empty } from "./Empty";
import { RunStory } from "./RunStory";
import { useActivityPanel } from "./store";
import { isActive } from "./story";
import type { Session } from "./types";
import { useActivity } from "./useActivity";

const SLIDE_MS = 300;

export default function ActivityPanel() {
  const { open, close } = useActivityPanel();
  const full = useFullView((s) => s.full);

  // Going to full view gives the office the whole window. The header button can still open the panel there.
  useEffect(() => {
    if (full) close();
  }, [full, close]);

  // The content stays until the panel has slid out. While it is closed nothing is loaded.
  const [filled, setFilled] = useState(open);
  useEffect(() => {
    if (open) return setFilled(true);
    const timer = setTimeout(() => setFilled(false), SLIDE_MS);
    return () => clearTimeout(timer);
  }, [open]);

  // Escape closes it, unless something on top of it used the key already
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      const other = document.querySelector('[role="dialog"], dialog[open]');
      if (e.key === "Escape" && !e.defaultPrevented && !other) close();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, close]);

  // z-15: over the header, under the agent's settings and the decor dialog
  return (
    <aside
      id="activity"
      aria-label="Activity"
      inert={!open}
      className={`absolute inset-y-0 right-0 z-15 flex w-122.5 max-w-full flex-col border-l border-neutral-300 bg-white transition-[translate,visibility] duration-300 ease-[cubic-bezier(0.3,0.8,0.3,1)] motion-reduce:transition-none ${open ? "shadow-[-12px_0_40px_rgba(0,0,0,0.08)]" : "invisible translate-x-full"}`}
    >
      {(open || filled) && <Content />}
    </aside>
  );
}

function Content() {
  const { agent, session, soon, look, lookSoon, close } = useActivityPanel();
  const { ready, online, story, sessions, atWork, reload } = useActivity(
    agent,
    session,
  );
  // with the names the user gave them
  const { team, state, settingsOf, save, layOff } = useAgentSettings();
  const who = team.find((a) => a.id === agent) ?? team[0];
  // Dev, Maya and Simran can't work yet: choosing one shows an empty mailbox and asks the server nothing
  const chosen = soon?.id ?? agent;

  const model = settingsOf(agent).model;

  // Whose settings are out. Not before they have arrived, and not for someone who was laid off
  const [config, setConfig] = useState<AgentId | null>(null);
  const configOpen =
    config === agent && !soon && !who.laidOff && state === "loaded";
  useEffect(() => {
    if (!configOpen) return;
    const onKey = (e: KeyboardEvent) => {
      const onTop = document.querySelector("dialog[open]"); // Layoff asks first
      if (e.key === "Escape" && !e.defaultPrevented && !onTop) setConfig(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [configOpen]);

  // Like any chat: the newest is at the bottom, and it stays in view unless you scrolled up to read
  const list = useRef<HTMLDivElement>(null);
  const atEnd = useRef(true);
  // biome-ignore lint/correctness/useExhaustiveDependencies: every change of the story can make the list longer
  useLayoutEffect(() => {
    if (!ready)
      atEnd.current = true; // another chat
    else if (atEnd.current && list.current)
      list.current.scrollTop = list.current.scrollHeight;
  }, [ready, story]);

  const sent = () => {
    atEnd.current = true;
    // A message always goes into the open chat. The first one also gives the chat its name
    if (session) look(agent);
    else if (!story.runs.length) reload();
  };

  // From the click on New until the new chat is on screen: as long as the open chat is still the one from before
  const openChat = sessions.find((s) => s.open)?.id ?? "none";
  const [before, setBefore] = useState<string | null>(null);
  const starting = before === openChat;

  const newChat = async () => {
    setBefore(openChat);
    const res = await fetch("/api/sessions", {
      method: "POST",
      body: JSON.stringify({ agent }),
    }).catch(() => null);
    if (!res?.ok) {
      setBefore(null);
      return toast.error("Couldn't start a new chat. Try again.");
    }
    look(agent);
    reload();
  };

  const deleteChat = async (id: string) => {
    const res = await fetch(`/api/sessions/${id}`, { method: "DELETE" }).catch(
      () => null,
    );
    if (res?.status === 409)
      return toast.error(
        `${who.name} is still working in it. Stop that first.`,
      );
    if (!res?.ok) return toast.error("Couldn't delete the chat. Try again.");
    if (id === session) look(agent); // it was on screen
    reload();
  };

  return (
    <>
      <header className="flex h-14 shrink-0 items-center justify-between pr-5 pl-4">
        <h2 className="text-sm font-semibold text-neutral-900">Activity</h2>
        <button
          type="button"
          aria-label="Close activity"
          title="Close"
          onClick={close} // in the same spot as the button that opened it
          className="grid size-9 cursor-pointer place-items-center rounded-xl border border-neutral-300 bg-white text-neutral-900 outline-none transition-colors hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900"
        >
          <X className="size-4" aria-hidden="true" />
        </button>
      </header>

      <AgentRow
        agents={[...team, ...SOON]}
        chosen={chosen}
        atWork={atWork}
        onChoose={(a) => {
          const ready = team.find((t) => t.id === a.id);
          if (ready) look(ready.id);
          else lookSoon(a);
        }}
      />

      {!soon && (sessions.length > 0 || !who.laidOff) && (
        <div className="flex items-center justify-end gap-2 border-b border-neutral-300 px-3 py-2">
          {sessions.length > 0 && (
            <Dropdown
              id="activity-chat"
              corners="rounded-lg"
              aria={{ "aria-label": `Chats with ${who.name}` }}
              value={session ?? sessions.find((s) => s.open)?.id ?? ""}
              options={sessions.map(asOption)}
              onChange={(id) =>
                look(agent, sessions.find((s) => s.id === id)?.open ? null : id)
              }
              onDelete={deleteChat}
            />
          )}
          {sessions.length > 0 && !who.laidOff && (
            <button
              type="button"
              aria-label="New chat"
              title="New chat"
              disabled={starting}
              aria-busy={starting}
              onClick={newChat}
              className={`${ROW_BUTTON} border border-neutral-300 bg-white text-neutral-900 hover:bg-neutral-100 disabled:cursor-default`}
            >
              {starting ? (
                <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <SquarePen className="size-3.5" aria-hidden="true" />
              )}
              New
            </button>
          )}
          {!who.laidOff && (
            <button
              type="button"
              title={`Settings of ${who.name}`}
              aria-haspopup="dialog"
              onClick={() => setConfig(agent)}
              className={`${ROW_BUTTON} bg-neutral-900 text-white hover:bg-neutral-700 focus-visible:ring-offset-2`}
            >
              <SlidersHorizontal className="size-3.5" aria-hidden="true" />
              Config
            </button>
          )}
        </div>
      )}

      {!online && (
        <output className="border-b border-neutral-300 px-4 py-2 text-xs text-neutral-900">
          Connection lost. The work goes on, connecting again.
        </output>
      )}

      <div
        ref={list}
        onScroll={({ currentTarget: at }) => {
          atEnd.current = at.scrollHeight - at.scrollTop - at.clientHeight < 40;
        }}
        className="min-h-0 flex-1 overflow-y-auto pr-2 pl-4 [scrollbar-gutter:stable]"
      >
        {soon && <Empty key={soon.id} who={soon} place="agent" />}
        {!soon && ready && !story.runs.length && (
          <Empty
            key={`${agent}:${session}`}
            who={who}
            place={session ? "old" : sessions.length ? "chat" : "agent"}
            onSent={who.laidOff ? undefined : reload}
          />
        )}
        <ul hidden={soon !== null}>
          {story.runs.toReversed().map((run) => (
            <RunStory
              key={run.id}
              run={run}
              steps={story.steps[run.id] ?? []}
              who={who}
              startOpen={run === story.runs[0] || isActive(run)}
            />
          ))}
        </ul>
      </div>

      {!soon && !who.laidOff && (
        <Composer key={agent} who={who} model={model} onSent={sent} />
      )}

      {configOpen && (
        <AgentSheet
          key={agent}
          agent={who}
          saved={settingsOf(agent)}
          onSave={(settings) => save(agent, settings)}
          onLayOff={agent === MANAGER ? undefined : () => layOff(agent)}
          onClose={() => setConfig(null)}
        />
      )}
    </>
  );
}

const ROW_BUTTON =
  "flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-[13px] font-medium outline-none transition-colors focus-visible:ring-2 focus-visible:ring-neutral-900";

const DAY = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
});
const asOption = ({ id, title, createdAt, open }: Session) => ({
  id,
  name: title,
  icon: (
    <MessageCircle
      className="size-4 shrink-0 text-neutral-600"
      aria-hidden="true"
    />
  ),
  note: open ? "Now" : DAY.format(createdAt),
});

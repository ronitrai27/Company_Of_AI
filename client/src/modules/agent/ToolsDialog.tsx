// Which tools of one app one agent has: on or off. If an action then waits for a yes is decided in Settings, for the
// whole company, so that is only shown here.
import { Loader2, Plus, X } from "lucide-react";
import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { APPS, type App, logoOf } from "@/modules/connections/apps";
import { useConnections } from "@/modules/connections/store";
import {
  groupsOf,
  isFree,
  type SavedTools,
  type ToolGroup,
  type ToolKind,
  toolsOf,
} from "@/modules/connections/tools";
import type { AgentLook } from "@/modules/office/agents";
import { Switch } from "@/modules/settings/fields";
import type { Mode } from "@/modules/settings/options";
import { Picture } from "@/modules/shell/Picture";

type Modes = Record<Exclude<ToolKind, "read">, Mode>;
/** what GET /api/agents/tools answers */
export type ToolsOfAgent = { tools: SavedTools; modes: Modes };

const ring = "outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";
const MODE = { allow: "No need to ask", ask: "Asks you first", never: "Never" };

export function ToolsDialog({
  agent,
  app,
  saved,
  modes,
  onSaved,
  onClose,
}: {
  agent: AgentLook;
  app: App;
  /** the tools that are on now */
  saved: string[];
  modes: Modes;
  onSaved: (tools: string[]) => void;
  onClose: () => void;
}) {
  const [on, setOn] = useState(saved);
  const [busy, setBusy] = useState(false);

  const { connections, setOpen } = useConnections();
  const more = APPS.filter(
    ({ slug, only }) => !only && !connections?.some((c) => c.slug === slug),
  );

  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
    dialog.current?.focus(); // else the first button gets a focus ring on opening
  }, []);

  const dirty =
    on.length !== saved.length || on.some((tool) => !saved.includes(tool));
  const set = (tools: string[], value: boolean) =>
    setOn((now) => [
      ...now.filter((tool) => !tools.includes(tool)),
      ...(value ? tools : []),
    ]);

  const save = async () => {
    setBusy(true);
    const res = await fetch("/api/agents/tools", {
      method: "PUT",
      body: JSON.stringify({ agent: agent.id, app: app.slug, tools: on }),
    }).catch(() => null);
    setBusy(false);
    if (!res?.ok) {
      toast.error("Couldn't save. Try again.");
      return;
    }
    toast.success(`${app.name} tools of ${agent.name} are updated.`);
    onSaved(on);
    onClose();
  };

  return (
    <dialog
      ref={dialog}
      tabIndex={-1}
      aria-labelledby="tools-title"
      onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && !dirty && onClose()} // a slip must not lose changes
      onKeyDown={(e) => e.key === "Escape" && e.stopPropagation()} // Escape also closes the agent's panel
      className="m-auto w-232 max-w-[calc(100%-2rem)] overflow-hidden rounded-2xl bg-white p-0 text-neutral-900 shadow-[0_24px_70px_rgba(0,0,0,0.22)] outline-none transition duration-200 backdrop:bg-neutral-900/30 backdrop:backdrop-blur-[2px] motion-reduce:transition-none starting:translate-y-2 starting:scale-[0.97] starting:opacity-0"
    >
      <div className="flex max-h-[88vh] flex-col">
        <header className="relative flex h-32 shrink-0 items-end justify-between gap-4 p-4">
          <Picture
            src="/backgrounds/hills.webp"
            fill
            className="object-cover"
          />
          <div className="relative flex min-w-0 items-center gap-3 rounded-xl bg-white py-2 pr-4 pl-2 shadow-md shadow-black/10">
            <span className="grid size-10 shrink-0 place-items-center rounded-lg border border-neutral-300">
              <Image
                src={logoOf(app)}
                alt=""
                width={24}
                height={24}
                unoptimized
                className="size-6 object-contain"
              />
            </span>
            <div className="min-w-0">
              <h2
                id="tools-title"
                className="text-base leading-tight font-semibold tracking-tight"
              >
                {app.name}
              </h2>
              <p className="truncate text-xs text-neutral-600 tabular-nums">
                {on.length} of {toolsOf(app.slug, agent.job).length} tools on
                for {agent.name}
              </p>
            </div>
          </div>
          {!app.only && (
            <button
              type="button"
              aria-haspopup="dialog"
              onClick={() => setOpen(true)} // opens on top, so unsaved switches stay
              className={`relative flex shrink-0 cursor-pointer items-center gap-3 rounded-xl bg-white py-2 pr-3 pl-4 text-left shadow-md shadow-black/10 transition-colors hover:bg-neutral-100 ${ring}`}
            >
              <span>
                <span className="block text-[13px] leading-tight font-semibold">
                  Connect more apps
                </span>
                <span className="block text-xs text-neutral-600">
                  Give {agent.name} more access
                </span>
              </span>
              <span className="hidden items-center sm:flex" aria-hidden="true">
                {more.slice(0, 3).map((other) => (
                  <span
                    key={other.slug}
                    className="-ml-1.5 grid size-8 place-items-center rounded-full border border-neutral-300 bg-white first:ml-0"
                  >
                    <Image
                      src={logoOf(other)}
                      alt=""
                      width={16}
                      height={16}
                      unoptimized
                      className="size-4 object-contain"
                    />
                  </span>
                ))}
                <span className="-ml-1.5 grid size-8 place-items-center rounded-full bg-neutral-900 text-white">
                  <Plus className="size-4" />
                </span>
              </span>
            </button>
          )}
          <button
            type="button"
            aria-label="Close"
            title="Close"
            onClick={onClose}
            className={`absolute top-3 right-3 grid size-8 cursor-pointer place-items-center rounded-full bg-white shadow-md shadow-black/10 transition-colors hover:bg-neutral-100 ${ring}`}
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        </header>

        {/* the groups flow into columns, so a whole app fits without scrolling */}
        <div className="min-h-0 gap-4 overflow-y-auto px-4 pt-4 sm:columns-2 md:columns-3">
          {groupsOf(app.slug, agent.job).map((group) => (
            <Group
              key={group.title}
              group={group}
              hint={
                group.kind === "read"
                  ? "Always allowed"
                  : MODE[modes[group.kind]]
              }
              on={on}
              set={set}
              free={(tool) => isFree(agent.job, tool)}
            />
          ))}
        </div>

        <footer className="flex shrink-0 justify-end gap-2 border-t border-neutral-300 px-4 py-3">
          <button
            type="button"
            onClick={onClose}
            className={`h-9 cursor-pointer rounded-md border border-neutral-300 px-3.5 text-[13px] font-medium transition-colors hover:bg-neutral-100 ${ring}`}
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={save}
            disabled={!dirty || busy}
            className={`flex h-9 min-w-28 cursor-pointer items-center justify-center gap-2 rounded-md bg-neutral-900 px-4 text-[13px] font-medium text-white transition-colors hover:bg-neutral-700 disabled:cursor-default disabled:bg-neutral-200 disabled:text-neutral-600 ${ring}`}
          >
            {busy && (
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
            )}
            Save changes
          </button>
        </footer>
      </div>
    </dialog>
  );
}

function Group({
  group,
  hint,
  on,
  set,
  free,
}: {
  group: ToolGroup;
  /** what Settings says about this kind of action */
  hint: string;
  on: string[];
  set: (tools: string[], value: boolean) => void;
  /** used without asking, whatever Settings says about its kind */
  free: (tool: string) => boolean;
}) {
  const tools = Object.keys(group.tools);
  const all = tools.every((tool) => on.includes(tool));
  return (
    <section className="mb-4 break-inside-avoid">
      <div className="mb-2 flex items-baseline gap-2">
        <h3 className="text-[13px] font-semibold">{group.title}</h3>
        <p className="text-xs text-neutral-600">{hint}</p>
        {tools.length > 1 && (
          <button
            type="button"
            aria-label={`${group.title}: turn all ${all ? "off" : "on"}`}
            onClick={() => set(tools, !all)}
            className={`ml-auto cursor-pointer rounded text-xs font-medium text-neutral-600 transition-colors hover:text-neutral-900 ${ring}`}
          >
            Turn all {all ? "off" : "on"}
          </button>
        )}
      </div>
      <ul className="divide-y divide-neutral-300 rounded-md border border-neutral-300">
        {tools.map((tool) => (
          <li
            key={tool}
            className="flex items-center justify-between gap-4 px-3 py-2"
          >
            <span className="text-[13px] leading-snug">
              {group.tools[tool]}
              {group.kind !== "read" && free(tool) && (
                <span className="block text-xs text-neutral-600">
                  {MODE.allow}
                </span>
              )}
            </span>
            <span className="shrink-0">
              <Switch
                label={group.tools[tool]}
                on={on.includes(tool)}
                onChange={(value) => set([tool], value)}
              />
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

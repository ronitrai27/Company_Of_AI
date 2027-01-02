// The apps of the company in an agent's panel, three in a row. An app is connected once for everyone; a card opens
// which of its tools this agent has. An agent's own apps are always there, with Connect on the ones that are not yet.
import { Pencil, Plug, Plus, RotateCw } from "lucide-react";
import Image from "next/image";
import { useCallback, useEffect, useState } from "react";
import { APPS, type App, logoOf } from "@/modules/connections/apps";
import { useConnections } from "@/modules/connections/store";
import { canUse, startTools, toolsOf } from "@/modules/connections/tools";
import type { AgentLook } from "@/modules/office/agents";
import { ToolsDialog, type ToolsOfAgent } from "./ToolsDialog";

const ring = "outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

export function ConnectedApps({ agent }: { agent: AgentLook }) {
  const { connections, setOpen, connect, busy, connecting } = useConnections();
  const [editing, setEditing] = useState<App | null>(null);
  const [data, setData] = useState<ToolsOfAgent | null>(null);
  const [failed, setFailed] = useState(false);
  const apps = APPS.filter(
    ({ slug, only }) =>
      canUse(agent.job, slug) &&
      connections &&
      (only || connections.some((c) => c.slug === slug)),
  );
  // an agent with only apps of its own has no more to connect
  const moreToConnect = APPS.some(
    (app) => !app.only && canUse(agent.job, app.slug),
  );

  const load = useCallback(async () => {
    setFailed(false);
    try {
      const res = await fetch(`/api/agents/tools?agent=${agent.id}`);
      if (!res.ok) throw new Error(await res.text());
      setData(await res.json());
    } catch {
      setFailed(true);
    }
  }, [agent.id]);
  useEffect(() => void load(), [load]);

  const onOf = (slug: string) =>
    data?.tools[slug] ?? startTools(agent.job, slug);

  const isExpired = (slug: string) =>
    connections?.some((c) => c.slug === slug && c.state === "expired");
  const isNew = (slug: string) => !connections?.some((c) => c.slug === slug);

  return (
    <section className="py-3">
      <h3 className="mb-1.5 text-[13px] font-medium text-neutral-900">
        Connected apps
      </h3>
      {apps.length > 0 ? (
        <ul className="grid grid-cols-3 gap-2">
          {apps.map((app) => (
            <li key={app.slug}>
              <button
                type="button"
                aria-label={
                  isNew(app.slug)
                    ? `Connect ${app.name}`
                    : isExpired(app.slug)
                      ? `Reconnect ${app.name}`
                      : `Edit the ${app.name} tools of ${agent.name}`
                }
                aria-haspopup={isExpired(app.slug) ? undefined : "dialog"}
                disabled={
                  isExpired(app.slug)
                    ? Boolean(busy) || connecting.includes(app.slug)
                    : !data && !isNew(app.slug)
                }
                onClick={() =>
                  isNew(app.slug)
                    ? setOpen(true)
                    : isExpired(app.slug)
                      ? connect(app)
                      : setEditing(app)
                }
                className={`group flex h-full w-full cursor-pointer flex-col rounded-md border border-neutral-300 p-3 text-left transition-colors hover:border-neutral-900 disabled:cursor-default disabled:hover:border-neutral-300 ${ring}`}
              >
                <span className="flex w-full items-start justify-between">
                  <Image
                    src={logoOf(app)}
                    alt=""
                    width={28}
                    height={28}
                    unoptimized
                    className="size-7 object-contain"
                  />
                  <span className="grid size-7 place-items-center rounded-md border border-neutral-300 text-neutral-600 transition-colors group-hover:border-neutral-900 group-hover:bg-neutral-900 group-hover:text-white">
                    {isNew(app.slug) ? (
                      <Plug className="size-3.5" aria-hidden="true" />
                    ) : isExpired(app.slug) ? (
                      <RotateCw className="size-3.5" aria-hidden="true" />
                    ) : (
                      <Pencil className="size-3.5" aria-hidden="true" />
                    )}
                  </span>
                </span>
                <span className="mt-2 text-[13px] font-medium text-neutral-900">
                  {app.name}
                </span>
                {isNew(app.slug) ? (
                  <span className="text-xs text-neutral-600">
                    {connecting.includes(app.slug) ? "Connecting" : "Connect"}
                  </span>
                ) : isExpired(app.slug) ? (
                  <span className="text-xs text-amber-700">
                    {connecting.includes(app.slug)
                      ? "Connecting"
                      : "Expired. Reconnect"}
                  </span>
                ) : (
                  <span className="text-xs text-neutral-600 tabular-nums">
                    {data
                      ? `${onOf(app.slug).length} of ${toolsOf(app.slug, agent.job).length} tools on`
                      : `${toolsOf(app.slug, agent.job).length} tools`}
                  </span>
                )}
              </button>
            </li>
          ))}
          {moreToConnect && (
            <li>
              <button
                type="button"
                aria-haspopup="dialog"
                onClick={() => setOpen(true)}
                className={`flex h-full min-h-28 w-full cursor-pointer flex-col items-center justify-center gap-2 rounded-md border border-dashed border-neutral-300 p-3 text-center text-[13px] text-neutral-600 transition-colors hover:border-neutral-900 hover:text-neutral-900 ${ring}`}
              >
                <Plus className="size-5" aria-hidden="true" />
                Connect more apps
              </button>
            </li>
          )}
        </ul>
      ) : (
        <button
          type="button"
          aria-haspopup="dialog"
          onClick={() => setOpen(true)}
          className={`flex w-full cursor-pointer items-center justify-center gap-2 rounded-md border border-dashed border-neutral-300 px-3 py-3 text-[13px] text-neutral-600 transition-colors hover:bg-neutral-50 hover:text-neutral-900 ${ring}`}
        >
          <Plug className="size-4" aria-hidden="true" />
          {connections ? "Connect your apps" : "Looking for your apps"}
        </button>
      )}
      {failed && apps.length > 0 && (
        <p role="alert" className="mt-1.5 text-xs text-red-600">
          The tools can't be loaded right now.{" "}
          <button
            type="button"
            onClick={load}
            className={`cursor-pointer rounded font-medium underline ${ring}`}
          >
            Try again
          </button>
        </p>
      )}
      {editing && data && (
        <ToolsDialog
          agent={agent}
          app={editing}
          saved={onOf(editing.slug)}
          modes={data.modes}
          onSaved={(tools) =>
            setData({
              ...data,
              tools: { ...data.tools, [editing.slug]: tools },
            })
          }
          onClose={() => setEditing(null)}
        />
      )}
    </section>
  );
}

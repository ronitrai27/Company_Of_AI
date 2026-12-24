"use client";

import { Plus } from "lucide-react";
import Image from "next/image";
import { useState } from "react";
import type { AgentLook } from "./agents";

const MOST = 4; // faces in the bar; everyone else is behind the + button

/** The team in the bottom bar. The pictures come from infra/blender/build_agents.py. */
export function AgentFaces({
  agents,
  onAgent,
}: {
  agents: AgentLook[];
  onAgent: (agent: AgentLook) => void;
}) {
  const [open, setOpen] = useState(false);
  const more = agents.slice(MOST);

  return (
    <>
      <span className="px-3 text-sm font-medium text-neutral-900">Agents</span>
      <div className="flex gap-1">
        {agents.slice(0, MOST).map((agent) => (
          <button
            key={agent.id}
            type="button"
            title={`${agent.name}, ${agent.job}`}
            aria-label={`${agent.name}, ${agent.job}`}
            onClick={() => onAgent(agent)}
            className={`group ${tile}`}
          >
            <Face agent={agent} />
          </button>
        ))}

        {more.length > 0 && (
          // biome-ignore lint/a11y/noStaticElementInteractions: only listens for Escape and for focus leaving
          <div
            className="relative"
            onBlur={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
            }}
            onKeyDown={(e) => {
              if (e.key !== "Escape" || !open) return;
              e.stopPropagation(); // Escape also leaves full view
              setOpen(false);
            }}
          >
            <button
              type="button"
              title="More agents"
              aria-label={`${more.length} more agents`}
              aria-expanded={open}
              onClick={() => setOpen(!open)}
              className={`${tile} text-neutral-600 hover:text-neutral-900`}
            >
              <Plus className="size-[18px]" aria-hidden="true" />
            </button>
            {open && (
              <ul className="absolute bottom-full left-1/2 mb-3 max-h-72 w-56 -translate-x-1/2 overflow-y-auto rounded-2xl border border-neutral-300 bg-white p-1">
                {more.map((agent) => (
                  <li key={agent.id}>
                    <button
                      type="button"
                      onClick={() => {
                        setOpen(false);
                        onAgent(agent);
                      }}
                      className="group flex w-full cursor-pointer items-center gap-3 rounded-xl p-1.5 text-left outline-none hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900"
                    >
                      <span className="size-9 shrink-0 overflow-hidden rounded-lg border border-neutral-300 bg-white">
                        <Face agent={agent} />
                      </span>
                      <span className="min-w-0">
                        <span className="block truncate text-sm font-medium text-neutral-900">
                          {agent.name}
                        </span>
                        <span className="block truncate text-xs text-neutral-500">
                          {agent.job}
                        </span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </>
  );
}

const tile =
  "grid size-10 cursor-pointer place-items-center overflow-hidden rounded-lg border border-neutral-300 bg-white outline-none transition-colors hover:border-neutral-900 focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-1";

const Face = ({ agent }: { agent: AgentLook }) => (
  <Image
    src={`/agents/${agent.id}.webp`}
    alt=""
    width={160}
    height={160}
    unoptimized
    className="size-full object-contain transition-transform duration-200 group-hover:scale-110 motion-reduce:transition-none"
  />
);

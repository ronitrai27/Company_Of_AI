// The agents, side by side. When they don't all fit, the row scrolls sideways and shows arrow buttons.
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Teammate } from "@/modules/office/agents";
import { Picture } from "@/modules/shell/Picture";
import styles from "./activity.module.css";

export function AgentRow({
  agents,
  chosen,
  atWork,
  onChoose,
}: {
  agents: Teammate[];
  chosen: string;
  atWork: string[];
  onChoose: (agent: Teammate) => void;
}) {
  const row = useRef<HTMLDivElement>(null);
  const [more, setMore] = useState({ left: false, right: false });

  const measure = () => {
    const el = row.current;
    if (!el) return;
    const left = el.scrollLeft > 4;
    const right = el.scrollLeft + el.clientWidth < el.scrollWidth - 4;
    setMore((m) =>
      m.left === left && m.right === right ? m : { left, right },
    );
  };

  // biome-ignore lint/correctness/useExhaustiveDependencies: more or fewer agents change what fits
  useEffect(measure, [agents.length]);

  // Keeps the chosen agent in sight. Not scrollIntoView: that would also move the page behind the panel
  useEffect(() => {
    const el = row.current;
    const face = el?.querySelector<HTMLElement>(`[data-agent="${chosen}"]`);
    if (!el || !face) return;
    const edge = 48; // room for an arrow
    const start = face.offsetLeft - edge;
    const end = face.offsetLeft + face.offsetWidth + edge - el.clientWidth;
    if (el.scrollLeft > start) el.scrollTo({ left: start });
    else if (el.scrollLeft < end) el.scrollTo({ left: end });
  }, [chosen]);

  const move = (direction: 1 | -1) =>
    row.current?.scrollBy({ left: direction * row.current.clientWidth * 0.7 });

  return (
    <div className="relative border-b border-neutral-300">
      <div
        ref={row}
        onScroll={measure}
        className="flex gap-0.5 overflow-x-auto overscroll-x-contain px-3 pt-0.5 pb-3 [scrollbar-width:none] motion-safe:scroll-smooth"
      >
        {agents.map((a) => (
          <button
            key={a.id}
            type="button"
            data-agent={a.id}
            aria-pressed={a.id === chosen}
            title={`${a.name}, ${a.job}`}
            onClick={() => onChoose(a)}
            className="flex w-19 shrink-0 cursor-pointer flex-col items-center gap-1 rounded-xl border border-transparent py-2 outline-none transition-colors hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900 aria-pressed:border-neutral-300 aria-pressed:bg-neutral-100"
          >
            <span className="relative">
              <span
                className="relative block size-13 overflow-hidden rounded-full"
                style={{ backgroundColor: `${a.color}38` }}
              >
                <Picture
                  src={`/agents/${a.id}.webp`}
                  width={160}
                  height={160}
                  className="size-full object-contain"
                />
              </span>
              {atWork.includes(a.id) && (
                <span className="absolute right-0 bottom-0 grid size-3 place-items-center rounded-full bg-white">
                  <span
                    className={`size-2 rounded-full bg-emerald-600 ${styles.atWork}`}
                  />
                  <span className="sr-only">Working</span>
                </span>
              )}
            </span>
            <span className="max-w-full truncate px-1 text-xs font-medium text-neutral-900">
              {a.name}
            </span>
          </button>
        ))}
      </div>
      <Arrow side="left" show={more.left} onClick={() => move(-1)} />
      <Arrow side="right" show={more.right} onClick={() => move(1)} />
    </div>
  );
}

function Arrow({
  side,
  show,
  onClick,
}: {
  side: "left" | "right";
  show: boolean;
  onClick: () => void;
}) {
  const Icon = side === "left" ? ChevronLeft : ChevronRight;
  const place =
    side === "left"
      ? "left-0 justify-start bg-linear-to-r pl-2"
      : "right-0 justify-end bg-linear-to-l pr-2";
  return (
    <div
      inert={!show}
      className={`pointer-events-none absolute inset-y-0 flex w-16 items-center from-white from-40% to-transparent pb-3 transition-opacity duration-200 motion-reduce:transition-none ${place} ${show ? "" : "opacity-0"}`}
    >
      <button
        type="button"
        aria-label={side === "left" ? "Earlier agents" : "More agents"}
        onClick={onClick}
        className={`grid size-7 cursor-pointer place-items-center rounded-full border border-neutral-300 bg-white text-neutral-900 shadow-sm outline-none transition-colors hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900 ${show ? "pointer-events-auto" : ""}`}
      >
        <Icon className="size-4" aria-hidden="true" />
      </button>
    </div>
  );
}

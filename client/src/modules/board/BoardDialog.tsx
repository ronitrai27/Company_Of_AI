// The whiteboard, opened large: every card, closed until you want its details. On the wall there is only the name and the
// progress.
import {
  CalendarClock,
  Check,
  ChevronDown,
  Presentation,
  User,
  X,
} from "lucide-react";
import { useEffect, useRef } from "react";
import { Picture } from "@/modules/shell/Picture";
import { inOrder, progressOf, STATUS } from "./progress";
import { useBoard } from "./store";
import type { Card } from "./types";

const TONE: Partial<Record<Card["status"], string>> = {
  in_progress: "bg-blue-50 text-blue-700",
  checking: "bg-blue-50 text-blue-700",
  delivering: "bg-blue-50 text-blue-700",
  done: "bg-emerald-50 text-emerald-700",
  needs_approval: "bg-amber-50 text-amber-800",
  blocked: "bg-red-50 text-red-700",
  failed: "bg-red-50 text-red-700",
};
const DAY = new Intl.DateTimeFormat("en-IN", {
  weekday: "short",
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
});
const isLate = ({ deadline, status }: Card) =>
  deadline !== null && status !== "done" && deadline < Date.now();

export function BoardDialog({ onClose }: { onClose: () => void }) {
  const cards = inOrder(useBoard((s) => s.cards) ?? []);
  const done = cards.filter((c) => c.status === "done").length;
  const late = cards.filter(isLate).length;

  // showModal gives us the dimmed page behind, Escape, and the focus staying inside
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => dialog.current?.showModal(), []);

  return (
    <dialog
      ref={dialog}
      tabIndex={-1}
      aria-labelledby="board-title"
      onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && onClose()}
      onKeyDown={(e) => e.key === "Escape" && e.stopPropagation()} // Escape also leaves full view
      className="m-auto h-176 max-h-[88vh] w-192 max-w-[calc(100%-2rem)] overflow-hidden rounded-3xl bg-white p-0 text-neutral-900 shadow-[0_24px_70px_rgba(0,0,0,0.22)] outline-none transition duration-200 backdrop:bg-neutral-900/30 backdrop:backdrop-blur-[2px] motion-reduce:transition-none starting:translate-y-2 starting:scale-[0.97] starting:opacity-0"
    >
      <div className="flex h-full flex-col">
        <header className="relative h-44 shrink-0 overflow-hidden border-b border-neutral-300">
          <Picture
            src="/welcome/meadow.webp"
            fill
            className="object-cover object-[50%_58%]"
          />
          {/* two sheets of paper that stand in the flowers */}
          <div
            aria-hidden="true"
            className="absolute inset-x-0 top-7 mx-auto h-40 w-88 max-w-[calc(100%-7rem)] rounded-3xl bg-white/80"
          />
          <div className="absolute inset-x-0 top-11 bottom-0 mx-auto w-108 max-w-[calc(100%-4rem)] rounded-t-3xl bg-white px-6 pt-5 shadow-[0_-4px_24px_rgba(0,0,0,0.10)]">
            <div className="flex items-center gap-3.5">
              <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-neutral-900 text-white">
                <Presentation className="size-5" aria-hidden="true" />
              </span>
              <div className="min-w-0">
                <h2
                  id="board-title"
                  className="text-lg leading-tight font-semibold tracking-tight"
                >
                  Whiteboard
                </h2>
                <p className="mt-0.5 text-sm text-neutral-600 tabular-nums">
                  {cards.length
                    ? `${done} of ${cards.length} done`
                    : "No tasks yet"}
                  {late > 0 && (
                    <span className="text-red-700"> · {late} late</span>
                  )}
                </p>
              </div>
            </div>
            <Bar part={cards.length ? done / cards.length : 0} thick />
          </div>
          <button
            type="button"
            aria-label="Close"
            title="Close"
            onClick={onClose}
            className="absolute top-3 right-3 grid size-8 cursor-pointer place-items-center rounded-full bg-white shadow-md shadow-black/10 outline-none transition-colors hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        </header>

        {cards.length ? (
          <ul className="min-h-0 flex-1 space-y-2.5 overflow-y-auto overscroll-contain p-5">
            {cards.map((card) => (
              <CardRow key={card.id} card={card} />
            ))}
          </ul>
        ) : (
          <p className="m-auto max-w-72 p-6 text-center text-sm text-balance text-neutral-600">
            Tell the Manager what you need, and it goes up here.
          </p>
        )}
      </div>
    </dialog>
  );
}

function Bar({ part, thick }: { part: number; thick?: boolean }) {
  return (
    <div
      aria-hidden="true"
      className={`overflow-hidden rounded-full bg-neutral-200 ${thick ? "mt-5 h-2" : "h-1.5 w-20"}`}
    >
      <div
        className="h-full rounded-full bg-emerald-500 transition-[width] duration-500 motion-reduce:transition-none"
        style={{ width: `${part * 100}%` }}
      />
    </div>
  );
}

function CardRow({ card }: { card: Card }) {
  const { title, goal, status, reason, owner, forRole, deadline } = card;
  const part = progressOf(card);
  return (
    <li>
      <details className="group rounded-2xl border border-neutral-300 bg-neutral-50 transition-colors open:bg-white">
        <summary className="flex cursor-pointer list-none items-center gap-4 rounded-2xl p-4 outline-none transition-colors hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900 group-open:hover:bg-neutral-50 [&::-webkit-details-marker]:hidden">
          <div className="min-w-0 flex-1">
            <h3 className="text-[15px] leading-6 font-medium wrap-anywhere">
              {title}
            </h3>
            <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] text-neutral-600">
              <span className="flex items-center gap-1.5">
                <User className="size-3.5" aria-hidden="true" />
                {owner ??
                  (forRole ? `Nobody yet, fits ${forRole}` : "Nobody yet")}
              </span>
              {deadline && (
                <span
                  className={`flex items-center gap-1.5 ${isLate(card) ? "text-red-700" : ""}`}
                >
                  <CalendarClock className="size-3.5" aria-hidden="true" />
                  Due {DAY.format(deadline)}
                </span>
              )}
              <span className="flex items-center gap-2 tabular-nums">
                <Bar part={part} />
                {Math.round(part * 100)}%
              </span>
            </div>
          </div>
          <span
            className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium ${TONE[status] ?? "bg-neutral-200 text-neutral-700"}`}
          >
            {STATUS[status]}
          </span>
          <span className="grid size-8 shrink-0 place-items-center rounded-full border border-neutral-300 bg-white">
            <ChevronDown
              className="size-4 transition-transform group-open:rotate-180 motion-reduce:transition-none"
              aria-hidden="true"
            />
          </span>
        </summary>
        <div className="space-y-4 border-t border-neutral-300 p-4 text-sm leading-relaxed">
          {reason && <p className="wrap-anywhere text-red-700">{reason}</p>}
          <section>
            <h4 className="text-xs font-medium text-neutral-600">Goal</h4>
            <p className="mt-1 wrap-anywhere whitespace-pre-line">{goal}</p>
          </section>
          <section>
            <h4 className="text-xs font-medium text-neutral-600">Done when</h4>
            <ul className="mt-1.5 space-y-1.5">
              {card.doneWhen.map(({ text, done }) => (
                <li key={text} className="flex items-start gap-2.5">
                  <span
                    className={`mt-0.5 grid size-4.5 shrink-0 place-items-center rounded-md border ${done ? "border-emerald-500 bg-emerald-500 text-white" : "border-neutral-300"}`}
                  >
                    {done && (
                      <Check className="size-3" role="img" aria-label="Done:" />
                    )}
                  </span>
                  <span className="wrap-anywhere">{text}</span>
                </li>
              ))}
            </ul>
          </section>
          <p className="text-xs text-neutral-600">
            Added{card.madeBy ? ` by ${card.madeBy}` : ""},{" "}
            {DAY.format(card.createdAt)}
          </p>
        </div>
      </details>
    </li>
  );
}

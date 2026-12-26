// The plan board, opened large in the middle of the office. It shows the same plan as the whiteboard,
// all of it: nothing is cut off here.
import { ArrowRight, Check, X } from "lucide-react";
import { useEffect, useRef } from "react";
import { usePlan } from "./plan";

const NOTE_COLORS = ["bg-amber-100", "bg-rose-100", "bg-sky-100"];

export function PlanDialog({ onClose }: { onClose: () => void }) {
  const { title, steps, tasks, due, notes } = usePlan((s) => s.plan);
  const done = tasks.filter((t) => t.done).length;

  // showModal gives us the dimmed page behind, Escape, and the focus staying inside
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => dialog.current?.showModal(), []);

  return (
    <dialog
      ref={dialog}
      aria-labelledby="plan-title"
      onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && onClose()}
      onKeyDown={(e) => e.key === "Escape" && e.stopPropagation()} // Escape also leaves full view
      className="m-auto max-h-[85vh] w-140 max-w-[calc(100%-2rem)] overflow-y-auto rounded-3xl bg-white p-0 text-neutral-900 shadow-[0_24px_70px_rgba(0,0,0,0.22)] transition duration-200 backdrop:bg-neutral-900/30 backdrop:backdrop-blur-[2px] motion-reduce:transition-none starting:translate-y-2 starting:scale-[0.97] starting:opacity-0"
    >
      <div className="p-6">
        <header className="flex items-start justify-between gap-4">
          <div>
            <h2
              id="plan-title"
              className="text-lg font-semibold tracking-tight"
            >
              {title}
            </h2>
            <p className="mt-0.5 text-sm text-neutral-600">
              {done} of {tasks.length} done
              {due && (
                <span className="ml-2 rounded-full bg-red-50 px-2 py-0.5 text-xs font-medium text-red-600">
                  Due {due}
                </span>
              )}
            </p>
          </div>
          <button
            type="button"
            aria-label="Close"
            title="Close"
            onClick={onClose}
            className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-lg text-neutral-600 outline-none transition-colors hover:bg-neutral-100 hover:text-neutral-900 focus-visible:ring-2 focus-visible:ring-neutral-900"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        </header>

        <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-neutral-100">
          <div
            className="h-full rounded-full bg-emerald-500"
            style={{ width: `${(done / Math.max(1, tasks.length)) * 100}%` }}
          />
        </div>

        <ol className="mt-5 flex flex-wrap items-center gap-2">
          {steps.map((step, i) => (
            <li key={step} className="flex items-center gap-2">
              {i > 0 && (
                <ArrowRight
                  className="size-4 text-neutral-600"
                  aria-hidden="true"
                />
              )}
              <span className="rounded-xl border border-neutral-300 px-3 py-1.5 text-sm font-medium">
                {step}
              </span>
            </li>
          ))}
        </ol>

        <ul className="mt-5 divide-y divide-neutral-300 border-y border-neutral-300">
          {tasks.map((task) => (
            <li key={task.text} className="flex items-center gap-3 py-2.5">
              <span
                className={`grid size-5 shrink-0 place-items-center rounded-md border ${
                  task.done
                    ? "border-emerald-500 bg-emerald-500 text-white"
                    : "border-neutral-300"
                }`}
              >
                {task.done && (
                  <Check className="size-3.5" aria-label="Done:" role="img" />
                )}
              </span>
              <span
                className={`text-sm ${task.done ? "text-neutral-600 line-through" : ""}`}
              >
                {task.text}
              </span>
            </li>
          ))}
        </ul>

        {notes.length > 0 && (
          <ul className="mt-4 grid grid-cols-3 gap-2">
            {notes.map((note, i) => (
              <li
                key={note}
                className={`rounded-xl px-3 py-2.5 text-[13px] leading-snug ${NOTE_COLORS[i % NOTE_COLORS.length]}`}
              >
                {note}
              </li>
            ))}
          </ul>
        )}
      </div>
    </dialog>
  );
}

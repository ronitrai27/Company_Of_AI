// The timeline behind one reply, under one line ("Worked for 6 s") that opens or closes it.
import { ChevronRight } from "lucide-react";
import { useState } from "react";
import { waitingIn } from "./approval";
import { StepRow } from "./StepRow";
import type { Step } from "./types";

const LATEST = 12; // a run of hours has hundreds of steps: the newest ones matter most

export function Trace({
  steps,
  label,
  startOpen,
  now,
}: {
  steps: Step[];
  /** how long it has worked, and how that went */
  label: string;
  startOpen: boolean;
  now: number;
}) {
  const [chosen, setOpen] = useState(startOpen);
  const open = chosen || waitingIn(steps) !== undefined; // you have to see what waits for you
  const [all, setAll] = useState(false);
  const hidden = all ? 0 : Math.max(0, steps.length - LATEST);
  const failed = steps.filter(
    (s) =>
      s.status === "failed" &&
      (!s.approval || s.approval.status === "accepted"),
  ).length;

  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        disabled={!steps.length}
        onClick={() => setOpen(!open)}
        className="flex min-h-8 cursor-pointer items-center gap-2.5 rounded-md text-left text-[13px] text-neutral-600 tabular-nums outline-none transition-colors hover:text-neutral-900 focus-visible:ring-2 focus-visible:ring-neutral-900 disabled:cursor-default disabled:hover:text-neutral-600"
      >
        {steps.length > 0 && (
          <span className="grid size-6 shrink-0 place-items-center">
            <ChevronRight
              className={`size-4 transition-transform motion-reduce:transition-none ${open ? "rotate-90" : ""}`}
              aria-hidden="true"
            />
          </span>
        )}
        <span>
          {label}
          {failed > 0 && (
            <span className="text-red-700"> · {failed} failed</span>
          )}
        </span>
      </button>

      {open && (
        <>
          {hidden > 0 && (
            <button
              type="button"
              onClick={() => setAll(true)}
              className="mb-1 ml-8.5 cursor-pointer rounded-md text-xs text-neutral-600 underline decoration-neutral-400 underline-offset-2 outline-none hover:text-neutral-900 focus-visible:ring-2 focus-visible:ring-neutral-900"
            >
              Show {hidden} earlier {hidden === 1 ? "step" : "steps"}
            </button>
          )}
          <ol className="mt-0.5">
            {steps.slice(hidden).map((step) => (
              <StepRow
                key={`${step.turn}:${step.place}`}
                step={step}
                now={now}
              />
            ))}
          </ol>
        </>
      )}
    </div>
  );
}

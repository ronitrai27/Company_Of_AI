// One run from start to end: what was asked, who worked on it, the timeline, the answer, and what it took.
import { Square } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import type { Teammate } from "@/modules/office/agents";
import { waitedIn } from "./approval";
import { Markdown } from "./Markdown";
import { CopyButton, Thumbs } from "./ReplyActions";
import { duration, isActive, textOf } from "./story";
import { Trace } from "./Trace";
import type { Run, Step } from "./types";
import { useNow } from "./useNow";

const NUMBERS = new Intl.NumberFormat("en-IN");

export function RunStory({
  run,
  steps,
  who,
  startOpen,
}: {
  run: Run;
  steps: Step[];
  who: Teammate;
  startOpen: boolean;
}) {
  const active = isActive(run);
  const now = useNow(active);
  const tokens = run.tokensIn + run.tokensOut;
  const text = textOf(run, steps);

  return (
    <li className="border-b border-neutral-300 py-4 last:border-b-0">
      {run.kind === "chat" ? (
        <div className="mb-2 flex flex-col items-end gap-0.5">
          <p className="w-fit max-w-[88%] rounded-2xl bg-neutral-900 px-3.5 py-2 text-[13px] whitespace-pre-line wrap-anywhere text-white">
            {run.task}
          </p>
          <CopyButton text={run.task} />
        </div>
      ) : (
        <div className="mb-3">
          <p className="text-xs text-neutral-600">Background task</p>
          <p
            title={run.task}
            className="line-clamp-3 text-sm font-medium wrap-anywhere text-neutral-900"
          >
            {run.task}
          </p>
        </div>
      )}

      <div className="flex min-h-8 items-center gap-2.5">
        <p className="min-w-0 flex-1 truncate text-sm font-medium text-neutral-900">
          {who.name}
        </p>
        {active && <StopButton run={run} />}
      </div>

      <Trace
        steps={steps}
        label={workLabel(run, now, waitedIn(steps, now))}
        startOpen={startOpen}
        now={now}
      />

      {run.status === "failed" ? (
        <p className="mt-2 text-[13px] leading-relaxed whitespace-pre-line wrap-anywhere text-red-700">
          {run.result}
        </p>
      ) : (
        text && <Markdown text={text} writing={!run.result} />
      )}
      {!active && (
        <div className="mt-1.5 -ml-1.5 flex items-center">
          {text && <CopyButton text={text} />}
          {text && <Thumbs />}
          <p
            className="ml-1.5 text-xs text-neutral-600 tabular-nums"
            title={`${NUMBERS.format(run.tokensIn)} in, ${NUMBERS.format(run.tokensOut)} out`}
          >
            {NUMBERS.format(tokens)} tokens
          </p>
        </div>
      )}
    </li>
  );
}

/** "Working for 4 s", "Worked for 2 min 5 s", "Failed after 6 s" */
function workLabel(run: Run, now: number, waited: number) {
  if (run.stopping && isActive(run)) return "Stopping";
  if (run.status === "waiting") return "Waiting for your yes";
  if (!run.startedAt)
    return isActive(run) ? "Waiting to start" : "Stopped before it started";
  const took = duration((run.endedAt ?? now) - run.startedAt - waited);
  if (run.status === "failed") return `Failed after ${took}`;
  if (run.status === "stopped") return `Stopped after ${took}`;
  return `${isActive(run) ? "Working" : "Worked"} for ${took}`;
}

function StopButton({ run }: { run: Run }) {
  const [asked, setAsked] = useState(false);
  const stop = async () => {
    setAsked(true);
    const path = `/api/runs/${run.id}/stop`;
    const res = await fetch(path, { method: "POST" }).catch(() => null);
    if (res?.ok || res?.status === 409) return; // 409: it ended by itself just now
    setAsked(false);
    toast.error("Couldn't stop it. Try again.");
  };
  return (
    <button
      type="button"
      onClick={stop}
      disabled={asked || run.stopping}
      aria-label={`Stop: ${run.title}`}
      className="flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg border border-neutral-300 bg-white px-2.5 text-xs font-medium text-neutral-900 outline-none transition-colors hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900 disabled:cursor-default disabled:text-neutral-600 disabled:hover:bg-white"
    >
      <Square className="size-2.5 fill-current" aria-hidden="true" />
      Stop
    </button>
  );
}

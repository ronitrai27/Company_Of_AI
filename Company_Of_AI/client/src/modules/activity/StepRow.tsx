// One step of a run on the timeline: a thought, or a tool with the pages it read. Click a tool to see what was
// sent to it, what came back and how long it took.
import { ChevronRight, Loader2 } from "lucide-react";
import { ApprovalCard } from "./ApprovalCard";
import styles from "./activity.module.css";
import { KindIcon } from "./KindIcon";
import { LinkChips } from "./LinkChips";
import { Markdown } from "./Markdown";
import { kindOf } from "./stepKinds";
import { duration } from "./story";
import type { Step } from "./types";

const NUMBERS = new Intl.NumberFormat("en-IN");

const ENDINGS: Partial<Record<Step["status"], string>> = {
  queued: "Waiting",
  waiting: "Needs your yes",
  failed: "Failed",
  stopped: "Stopped",
};

export function StepRow({ step, now }: { step: Step; now: number }) {
  const { status, input, output, links, tries, approval } = step;
  // The card says it, and saying no is not an error
  const notAccepted =
    status === "failed" && !!approval && approval.status !== "accepted";
  const failed = status === "failed" && !notAccepted;
  const thought = step.kind === "progress";
  const kind = kindOf(step);
  const running = status === "running";
  const title = (running ? kind.doing : kind.did) ?? step.title;
  const took = step.startedAt && (step.endedAt ?? now) - step.startedAt;

  const line = (
    <>
      {thought ? (
        <span className="grid size-6 shrink-0 place-items-center">
          <span
            className={`size-1.5 rounded-full bg-neutral-400 ${running ? styles.atWork : ""}`}
          />
        </span>
      ) : (
        <KindIcon kind={kind} failed={failed} />
      )}
      <span className="min-w-0 text-[13px] leading-6 wrap-anywhere text-neutral-600">
        {title}
        {ENDINGS[status] && !notAccepted && (
          <span className={failed ? "text-red-700" : ""}>
            {" "}
            · {ENDINGS[status]}
          </span>
        )}
      </span>
      {!running && status !== "waiting" && took !== null && took > 0 && (
        <span
          className={`ml-auto shrink-0 pl-2 text-xs leading-6 text-neutral-600 tabular-nums ${thought ? "mr-5.5" : ""}`}
        >
          {step.tokensIn > 0 &&
            `${NUMBERS.format(step.tokensIn + step.tokensOut)} tokens · `}
          {duration(took)}
        </span>
      )}
      {running && !thought && (
        <Loader2
          className="mt-1.5 size-3 shrink-0 animate-spin text-neutral-600 motion-reduce:animate-none"
          aria-label="Working"
        />
      )}
    </>
  );

  return (
    <li className={`relative pb-3 ${styles.step}`}>
      {thought ? (
        <>
          <div
            className="flex items-start gap-2.5 py-0.5"
            title={running ? undefined : spent(step)}
          >
            {line}
          </div>
          {step.reasoning && (
            <div className="ml-8.5 border-l-2 border-neutral-300 pl-3 [&_*]:text-neutral-600 [&>div]:mt-0.5">
              <Markdown text={step.reasoning} writing={running} />
            </div>
          )}
        </>
      ) : (
        <details className="group/step">
          <summary className="flex cursor-pointer list-none items-start gap-2.5 rounded-md py-0.5 outline-none focus-visible:ring-2 focus-visible:ring-neutral-900 [&::-webkit-details-marker]:hidden">
            {line}
            <ChevronRight
              className="mt-1 -ml-1 size-4 shrink-0 text-neutral-600 opacity-0 transition group-hover/step:opacity-100 group-open/step:rotate-90 group-open/step:opacity-100 motion-reduce:transition-none"
              aria-hidden="true"
            />
          </summary>
          <div className="my-1 ml-8.5 space-y-2.5 rounded-md bg-neutral-50 p-3 text-xs wrap-anywhere text-neutral-900">
            {input ? <Block name="Asked for">{readable(input)}</Block> : null}
            {output && !notAccepted && (
              <Block name={failed ? "Why it failed" : "Came back"}>
                {output}
              </Block>
            )}
            <p className="text-neutral-600 tabular-nums">
              {took !== null && `Took ${duration(took)}`}
              {tries > 1 &&
                ` · Done again after an interruption (try ${tries})`}
            </p>
          </div>
        </details>
      )}
      {approval && <ApprovalCard approval={approval} />}
      <LinkChips links={links} />
    </li>
  );
}

/** What one thought took, when you point at it. */
function spent({ tokensIn, tokensOut, tokensThinking }: Step) {
  const parts = [
    `${NUMBERS.format(tokensIn)} tokens in`,
    `${NUMBERS.format(tokensOut)} out`,
    tokensThinking && `${NUMBERS.format(tokensThinking)} of them thinking`,
  ];
  return parts.filter(Boolean).join(", ");
}

function Block({ name, children }: { name: string; children: string }) {
  return (
    <div>
      <p className="mb-1 text-neutral-600">{name}</p>
      <pre className="max-h-56 overflow-auto font-sans whitespace-pre-wrap">
        {children}
      </pre>
    </div>
  );
}

/** { query: "x", results: 5 } as "query: x" and "results: 5" on their own lines. What is empty is left out. */
function readable(input: unknown): string {
  if (typeof input !== "object" || input === null) return String(input);
  return Object.entries(input)
    .filter(([, value]) => value !== "" && value !== null)
    .map(([name, value]) => {
      const list =
        Array.isArray(value) && value.every((v) => typeof v === "string");
      const text = list
        ? value.map((v) => `\n- ${v}`).join("")
        : typeof value === "string"
          ? value
          : JSON.stringify(value);
      return `${name.replaceAll("_", " ")}: ${text}`;
    })
    .join("\n");
}

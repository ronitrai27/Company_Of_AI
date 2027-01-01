// The card of an action that needs your yes. It shows exactly what will be sent, and stays in the timeline afterwards
// with what you answered.
import { Check, ChevronRight, Clock, X } from "lucide-react";
import { fieldsOf, useDecide } from "./approval";
import type { Approval } from "./types";

const TIME = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
});

const ANSWERS = {
  accepted: { Icon: Check, text: "Accepted", look: "text-emerald-700" },
  rejected: { Icon: X, text: "Rejected", look: "text-red-700" },
  expired: { Icon: Clock, text: "No answer in time", look: "text-neutral-600" },
  cancelled: { Icon: X, text: "Cancelled", look: "text-neutral-600" },
};

export function ApprovalCard({ approval }: { approval: Approval }) {
  if (approval.status === "waiting")
    return (
      <section
        aria-label="Needs your yes"
        className="mt-1.5 mb-1 ml-8.5 overflow-hidden rounded-xl border border-neutral-300 bg-white"
      >
        <Fields approval={approval} />
        <div className="flex gap-2 border-t border-neutral-300 p-2.5">
          <Answers id={approval.id} />
        </div>
      </section>
    );

  const { Icon, text, look } = ANSWERS[approval.status];
  return (
    <details className="group/answer mt-1.5 mb-1 ml-8.5 overflow-hidden rounded-xl border border-neutral-300 bg-white">
      <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-[13px] outline-none focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-inset [&::-webkit-details-marker]:hidden">
        <Icon className={`size-4 shrink-0 ${look}`} aria-hidden="true" />
        <span className={`font-medium ${look}`}>{text}</span>
        <span className="text-xs text-neutral-600 tabular-nums">
          {approval.decidedAt && TIME.format(approval.decidedAt)}
        </span>
        <ChevronRight
          className="ml-auto size-4 shrink-0 text-neutral-600 transition-transform group-open/answer:rotate-90 motion-reduce:transition-none"
          aria-hidden="true"
        />
      </summary>
      <div className="border-t border-neutral-300">
        <Fields approval={approval} />
      </div>
    </details>
  );
}

function Fields({ approval }: { approval: Approval }) {
  return (
    <dl className="max-h-80 space-y-2 overflow-y-auto p-3 text-[13px] leading-relaxed">
      {fieldsOf(approval).map(({ name, text }) => (
        <div key={name} className="flex gap-3">
          <dt className="w-16 shrink-0 text-neutral-600">{name}</dt>
          <dd className="min-w-0 flex-1 whitespace-pre-line wrap-anywhere text-neutral-900">
            {text}
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** Reject and Accept. `dark`: on the black badge at the top. */
export function Answers({ id, dark = false }: { id: string; dark?: boolean }) {
  const { busy, decide } = useDecide(id);
  const both =
    "flex h-9 flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-lg text-[13px] font-medium outline-none transition-colors focus-visible:ring-2 disabled:cursor-default disabled:opacity-60";
  const reject = dark
    ? "bg-neutral-800 text-white hover:bg-neutral-700 focus-visible:ring-neutral-400"
    : "border border-neutral-300 bg-white text-neutral-900 hover:bg-neutral-100 focus-visible:ring-neutral-900";
  const accept = dark
    ? "bg-white text-black hover:bg-neutral-200 focus-visible:ring-neutral-400"
    : "bg-neutral-900 text-white hover:bg-neutral-700 focus-visible:ring-neutral-900 focus-visible:ring-offset-2";
  return (
    <>
      <button
        type="button"
        disabled={busy}
        onClick={() => decide(false)}
        className={`${both} ${reject}`}
      >
        <X className="size-4" aria-hidden="true" />
        Reject
      </button>
      <button
        type="button"
        disabled={busy}
        onClick={() => decide(true)}
        className={`${both} ${accept}`}
      >
        <Check className="size-4" aria-hidden="true" />
        Accept
      </button>
    </>
  );
}

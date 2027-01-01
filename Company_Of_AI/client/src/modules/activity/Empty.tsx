// What the panel shows when there is nothing yet, with one button to change that.
import { useState } from "react";
import type { Teammate } from "@/modules/office/agents";
import { Mailbox, Ufo } from "./EmptyArt";
import { send } from "./send";

/** "the manager", "the GTM lead" */
const roleOf = ({ job }: Teammate) =>
  job === "GTM" ? "the GTM lead" : `the ${job.toLowerCase()}`;

export function Empty({
  who,
  place,
  onSent,
}: {
  who: Teammate;
  /** "agent": never had any work. "chat": a new chat. "old": an earlier chat without a word in it */
  place: "agent" | "chat" | "old";
  /** left out: this agent can't get messages, so there is no button */
  onSent?: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const role = roleOf(who);

  const hello = async () => {
    setBusy(true);
    const sent = await send(who, `Hello ${who.name}!`, crypto.randomUUID());
    setBusy(false);
    if (sent) onSent?.();
  };

  return (
    <div className="flex min-h-full flex-col items-center justify-center px-4 pb-16 text-center transition-opacity duration-300 motion-reduce:transition-none starting:opacity-0">
      {place === "agent" ? (
        <Mailbox color={who.color} />
      ) : (
        <Ufo color={who.color} />
      )}
      <h3 className="mt-3 text-[15px] font-semibold text-neutral-900">
        {place === "agent"
          ? `No messages for ${who.name} yet`
          : place === "chat"
            ? "Nothing in this chat yet"
            : "Nothing was said in this chat"}
      </h3>
      {onSent && place !== "old" && (
        <>
          <p className="mt-1 max-w-64 text-[13px] leading-relaxed text-pretty text-neutral-600">
            Message {role} to see every step and your chat history here.
          </p>
          <button
            type="button"
            onClick={hello}
            disabled={busy}
            className="mt-4 h-9 cursor-pointer rounded-xl bg-neutral-900 px-4 text-[13px] font-medium text-white outline-none transition-colors hover:bg-neutral-700 focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2 disabled:cursor-default disabled:bg-neutral-700"
          >
            Say hello to {role}
          </button>
        </>
      )}
    </div>
  );
}

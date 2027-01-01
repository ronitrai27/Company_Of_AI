"use client";

// The black badge hanging from the top while you talk to an agent: what it just did, and what it does now. On a voice call
// it says whose turn it is: listening, thinking, replying.
// Only chat answers. Long background work stays in the side panel, until something in it needs your yes: then you can
// accept or reject it right here.
import { useEffect, useRef, useState } from "react";
import { useAgentSettings } from "@/modules/agent/useAgentSettings";
import { useVoice } from "@/modules/voice/store";
import { Answers } from "./ApprovalCard";
import styles from "./activity.module.css";
import { fieldsOf, waitingIn } from "./approval";
import { callState } from "./callState";
import { useActivityPanel } from "./store";
import { isActive, liveLines } from "./story";
import { useLive } from "./useLive";

const READ_MS = 6000; // how long an answer stays

export function LiveBadge() {
  const run = useLive();
  const call = useVoice((s) => s.call);
  const { open, openChat } = useActivityPanel();
  const { team } = useAgentSettings(); // with the names the user gave them
  // On a call the written news waits, unless it needs your yes or it is all that happens
  const atWork = run && isActive(run.run);
  const needsYou = atWork && waitingIn(run.steps);
  const live =
    !call || needsYou || (atWork && call.mood === "quiet" && !call.looking)
      ? run
      : null;
  const [shown, setShown] = useState(run);
  const [talk, setTalk] = useState(call); // null: the badge is about `shown`
  const [visible, setVisible] = useState(false);
  const heard = useRef<typeof run>(null); // came during a call, so it is no news after it

  // What it last said stays on the badge while it slides away
  useEffect(() => {
    if (call && !live) {
      setTalk(call);
      heard.current = run;
      return setVisible(true);
    }
    if (!live || (live === heard.current && !isActive(live.run)))
      return setVisible(false);
    setTalk(null);
    setShown(live);
    setVisible(true);
    if (isActive(live.run)) return;
    const hide = setTimeout(() => setVisible(false), READ_MS);
    return () => clearTimeout(hide);
  }, [run, live, call]);

  const who = team.find((a) => a.id === (talk ?? shown)?.agent);
  const state = talk && callState(talk);
  const lines = state
    ? { before: "On a call", now: state.text }
    : shown && liveLines(shown.run, shown.steps);
  const asks = !talk && shown && isActive(shown.run) && waitingIn(shown.steps);
  const approval = asks ? asks.approval : null;
  const busy =
    state?.busy ?? (shown ? isActive(shown.run) && !approval : false);

  // z-14: over the header, under the side panel and dialogs. It moves aside when the panel is open
  return (
    <div
      className={`pointer-events-none absolute top-0 left-0 z-14 flex justify-center transition-[right] duration-300 motion-reduce:transition-none ${open ? "right-122.5" : "right-0"}`}
    >
      {who && lines && (
        <output
          aria-live="polite"
          inert={!visible}
          className={`block transition-[translate,visibility] duration-500 ease-[cubic-bezier(0.3,0.9,0.3,1)] motion-reduce:transition-none starting:-translate-y-full ${visible ? "pointer-events-auto" : "invisible -translate-y-full"}`}
        >
          <div
            className={`${styles.notch} relative rounded-b-3xl bg-black shadow-[0_10px_30px_rgba(0,0,0,0.18)] ${approval ? "w-96" : "w-80"}`}
          >
            <button
              type="button"
              title={`See the chat of ${who.name}`}
              onClick={() => openChat(who.id)}
              className="flex w-full cursor-pointer flex-col items-center gap-1 rounded-b-3xl px-5 pt-2 pb-3 outline-none focus-visible:ring-2 focus-visible:ring-neutral-500"
            >
              <span className="max-w-full truncate text-xs text-neutral-400">
                <span className="text-neutral-200">{who.name}</span> ·{" "}
                {lines.before}
              </span>
              <span className="flex max-w-full items-center gap-2.5 text-sm font-medium text-white">
                {busy && (
                  <span className="flex shrink-0 gap-0.5" aria-hidden="true">
                    {[0, 1, 2].map((i) => (
                      <span
                        key={i}
                        className={`size-1.5 ${styles.pixel}`}
                        style={{
                          backgroundColor: who.color,
                          animationDelay: `${i * 0.2}s`,
                        }}
                      />
                    ))}
                  </span>
                )}
                <span className="truncate">{lines.now}</span>
              </span>
              {approval && (
                <span className="mt-1 line-clamp-3 w-full text-left text-xs leading-relaxed wrap-anywhere text-neutral-300">
                  {fieldsOf(approval)
                    .filter((f) => f.name !== "Subject")
                    .map((f) => `${f.name}: ${f.text}`)
                    .join(" · ")}
                </span>
              )}
            </button>
            {approval && (
              <div className="flex gap-2 px-4 pb-4">
                <Answers key={approval.id} id={approval.id} dark />
              </div>
            )}
          </div>
        </output>
      )}
    </div>
  );
}

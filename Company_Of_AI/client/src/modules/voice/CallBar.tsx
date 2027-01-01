"use client";

// Waits for "Hey <name>" on every page, and shows the call: who you talk to, the last words and end.
// Your mic is in the bar below the office (MicButton).
// The whole conversation is in the side panel; open it when you want to read it.
import { PhoneOff } from "lucide-react";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { toast } from "sonner";
import styles from "@/modules/activity/activity.module.css";
import { useActivityPanel } from "@/modules/activity/store";
import { speechMaker } from "@/modules/activity/useSpeech";
import { useAgentSettings } from "@/modules/agent/useAgentSettings";
import { hangUp, startCall } from "./call";
import { listenForNames } from "./listen";
import { isFirstTime, useVoice, wasOn } from "./store";

const button =
  "grid size-9 shrink-0 cursor-pointer place-items-center rounded-full outline-none transition-colors focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-1";

const watchTab = (tell: () => void) => {
  document.addEventListener("visibilitychange", tell);
  return () => document.removeEventListener("visibilitychange", tell);
};

export function CallBar() {
  const { on, dictating, call } = useVoice();
  const { team } = useAgentSettings(); // with the names the user gave them
  const open = useActivityPanel((s) => s.open);
  const hidden = useSyncExternalStore(
    watchTab,
    () => document.hidden,
    () => true,
  );
  const [shown, setShown] = useState(call); // the last words stay while it slides away
  const last = useRef(() => {}); // stops the listening before this one
  const callable = useRef(team);
  callable.current = team.filter((a) => !a.laidOff);

  useEffect(() => {
    if (!speechMaker()) return;
    fetch("/api/calls")
      .then((res) => (res.ok ? res.json() : null))
      .then((found) => {
        if (!found?.ready) return;
        if (isFirstTime()) {
          useVoice.getState().setOn(true);
          toast("Say “Hey” and a name or a role to call an agent.", {
            description:
              "Your browser listens while this page is open. Chrome turns speech into text at Google. The mic in the bar below the office stops it.",
            duration: 12_000,
          });
        }
        useVoice.setState({ can: true, on: wasOn() });
      })
      .catch(() => {});
    return hangUp; // leaving the app ends the call
  }, []);

  const calling = call !== null;
  useEffect(() => {
    if (!on || dictating || calling || hidden) return;
    let answered = false;
    last.current(); // also when a call never came so far
    const stop = listenForNames(
      () => callable.current,
      (id, rest) => {
        answered = true; // it goes on listening until the call takes over
        startCall(id, rest);
      },
      () => {
        useVoice.getState().setOn(false);
        toast.error("Allow the microphone for this page in your browser.");
      },
    );
    last.current = stop;
    return () => {
      if (!answered) stop();
    };
  }, [on, dictating, calling, hidden]);

  useEffect(() => {
    if (call) setShown(call);
  }, [call]);

  const who = team.find((a) => a.id === shown?.agent);
  // over the office's own bar, and beside the side panel
  return (
    <div
      className={`pointer-events-none absolute bottom-20 left-0 z-14 flex justify-center transition-[right] duration-300 motion-reduce:transition-none ${open ? "right-122.5" : "right-0"}`}
    >
      {shown && who && (
        <section
          aria-label={`Call with ${who.name}`}
          inert={!call}
          className={`flex w-104 max-w-[calc(100%-2rem)] items-center gap-3 rounded-2xl border border-neutral-300 bg-white py-2.5 pr-2.5 pl-4 shadow-[0_8px_30px_rgba(0,0,0,0.12)] transition-[opacity,translate,visibility] duration-300 motion-reduce:transition-none starting:translate-y-3 starting:opacity-0 ${call ? "pointer-events-auto" : "invisible translate-y-3 opacity-0"}`}
        >
          <span className="flex shrink-0 gap-0.5" aria-hidden="true">
            {[0, 1, 2].map((i) => (
              <span
                key={i}
                className={`size-1.5 ${shown.mood === "talking" || shown.status === "connecting" ? styles.pixel : ""}`}
                style={{
                  backgroundColor: who.color,
                  animationDelay: `${i * 0.2}s`,
                }}
              />
            ))}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs text-neutral-600">
              {shown.text && shown.who === "you" ? "You" : who.name}
            </p>
            <p className="line-clamp-2 text-[13px] leading-snug text-neutral-900">
              {shown.text ||
                (shown.status === "connecting" ? "On the way" : "Listening")}
            </p>
          </div>
          <button
            type="button"
            aria-label="End the call"
            title="End the call"
            onClick={hangUp}
            className={`${button} bg-red-600 text-white hover:bg-red-700`}
          >
            <PhoneOff className="size-4" aria-hidden="true" />
          </button>
        </section>
      )}
    </div>
  );
}

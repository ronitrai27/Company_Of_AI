// Waits for "Hey <name>" with the browser's own speech to text. Nothing is sent to our server, and it costs nothing.
import {
  type Heard,
  type Recognition,
  speechMaker,
} from "@/modules/activity/useSpeech";
import type { AgentId } from "@/modules/office/agents";
import { type Callable, findCall, restOf } from "./names";

const AGAIN_MS = 300;
const LONGEST_WAIT_MS = 30_000;
const DONE_MS = 800; // no new words for this long: the sentence is over
const LONGEST_REST_MS = 8000;

/** `rest` gives what is said right after the name, once the person stops talking. Call it when the call can take it. */
export type Called = (id: AgentId, rest: () => Promise<string>) => void;

/** What the pieces may say together: the best guess, then the other guesses for the first piece. */
function readings(pieces: Heard["results"][number][]) {
  const [first, ...later] = pieces;
  if (!first) return [];
  return Array.from(first).map((guess) =>
    [guess, ...later.map((piece) => piece[0])]
      .map((piece) => piece.transcript.trim())
      .filter(Boolean)
      .join(" "),
  );
}

/** Listens until somebody is called or `stop`. A browser ends listening by itself now and then, so it starts again. */
export function listenForNames(
  team: () => Callable[],
  onCalled: Called,
  onRefused: (error: string) => void,
) {
  const Maker = speechMaker();
  let mic: Recognition | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let wait = AGAIN_MS;
  let over = false;
  let called: {
    id: AgentId;
    /** the piece where the sentence with the name starts */
    from: number;
    used: number;
    rest: string;
    last: number;
  } | null = null;

  const end = () => {
    over = true;
    clearTimeout(timer);
    if (mic) {
      mic.onresult = mic.onerror = mic.onend = null;
      mic.abort();
    }
    mic = null;
  };

  const rest = async () => {
    const began = performance.now();
    while (called && mic && performance.now() - began < LONGEST_REST_MS) {
      if (performance.now() - called.last > DONE_MS) break;
      await new Promise((go) => setTimeout(go, 50));
    }
    end();
    return called?.rest ?? "";
  };

  const start = () => {
    if (!Maker || over) return;
    const now = new Maker();
    mic = now;
    now.lang = "en-IN"; // names, also between Hindi words
    now.continuous = true;
    now.interimResults = true;
    now.maxAlternatives = 3;
    now.onresult = ({ results, resultIndex }) => {
      wait = AGAIN_MS;
      const all = Array.from(results);
      if (!called) {
        // a sentence comes in pieces, and "hey" and the name are often not in the same one
        let from = resultIndex;
        while (from > 0 && !all[from - 1].isFinal) from--;
        for (const text of readings(all.slice(from))) {
          const found = findCall(text, team(), all.at(-1)?.isFinal);
          if (!found) continue;
          called = { ...found, from, last: performance.now() };
          onCalled(found.id, rest);
          return;
        }
        return;
      }
      const { id, from, used } = called;
      const texts = readings(all.slice(from));
      const again = texts
        .map((text) => findCall(text, team()))
        .find((found) => found?.id === id);
      const words = again?.rest ?? restOf(texts[0]?.split(" ") ?? [], used);
      if (words !== called.rest)
        called = { ...called, rest: words, last: performance.now() };
    };
    now.onerror = ({ error }) => {
      if (error === "not-allowed" || error === "service-not-allowed") {
        end();
        onRefused(error);
      } else if (error === "network" || error === "audio-capture")
        wait = Math.min(wait * 2, LONGEST_WAIT_MS);
    };
    now.onend = () => {
      mic = null;
      if (!over && !called) timer = setTimeout(start, wait);
    };
    try {
      now.start();
    } catch {
      timer = setTimeout(start, wait);
    }
  };

  start();
  return end;
}

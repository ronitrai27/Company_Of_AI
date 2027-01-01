// Puts the live changes into what is on screen. A change replaces what we had with the same id, so a change
// that arrives twice, or after a new snapshot, does no harm.
import { waitingIn } from "./approval.ts";
import { kindOf } from "./stepKinds.ts";
import type { Run, Snapshot, Step, Words } from "./types.ts";

export type Story = {
  /** newest first */
  runs: Run[];
  /** by run, in the order they happened */
  steps: Record<string, Step[]>;
  /** words whose place is not there yet */
  early: Words[];
};

const MOST_EARLY = 500;

export const EMPTY: Story = { runs: [], steps: {}, early: [] };

export const isActive = (run: Run) => run.endedAt === null;

export function withRun(story: Story, run: Run): Story {
  const others = story.runs.filter((r) => r.id !== run.id);
  const runs = [run, ...others].sort(
    (a, b) => b.createdAt - a.createdAt || b.id.localeCompare(a.id),
  );
  return { ...story, runs };
}

export function withStep(story: Story, step: Step): Story {
  const all = story.steps[step.runId] ?? [];
  const same = (s: Step) => s.turn === step.turn && s.place === step.place;
  const mine = all.find(same);
  // The saved row can be a second behind the words that came live
  if (mine && step.status === "running" && mine.tries === step.tries)
    step = {
      ...step,
      reasoning: longer(mine.reasoning, step.reasoning),
      draft: longer(mine.draft, step.draft),
    };
  const steps = [...all.filter((s) => !same(s)), step].sort(
    (a, b) => a.turn - b.turn || a.place - b.place,
  );
  const next = { ...story, steps: { ...story.steps, [step.runId]: steps } };
  if (step.place !== 0) return next;
  // words that came too early may fit now
  const early = story.early.filter(
    (w) => w.run === step.runId && w.turn === step.turn,
  );
  if (!early.length) return next;
  const others = story.early.filter((w) => !early.includes(w));
  return early.reduce(withWords, { ...next, early: others });
}

const longer = (live: string, saved: string) =>
  live.startsWith(saved) ? live : saved;

/** Adds a piece of text to the step that is being written. One that does not fit yet waits for the saved row. */
export function withWords(story: Story, words: Words): Story {
  const { run, turn, part, at, text } = words;
  const steps = story.steps[run] ?? [];
  const step = steps.find((s) => s.turn === turn && s.place === 0);
  if (step && step.status !== "running") return story; // it is complete
  if (!step || at > step[part].length)
    return { ...story, early: [...story.early, words].slice(-MOST_EARLY) };
  if (at > 0 && at + text.length <= step[part].length) return story; // we have it
  const longerStep = { ...step, [part]: step[part].slice(0, at) + text };
  return {
    ...story,
    steps: {
      ...story.steps,
      [run]: steps.map((s) => (s === step ? longerStep : s)),
    },
  };
}

/** What the agent has said until now: the answer, or as much of it as there is. */
export const textOf = (run: Run, steps: Step[]) =>
  run.result || (steps.findLast((s) => s.place === 0)?.draft ?? "");

export function fromSnapshot({ runs, steps }: Snapshot): Story {
  return steps.reduce(withStep, runs.reduce(withRun, EMPTY));
}

export function duration(ms: number) {
  const seconds = Math.max(0, ms) / 1000;
  if (seconds < 10) return `${seconds.toFixed(1)} s`;
  if (seconds < 60) return `${Math.floor(seconds)} s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min ${Math.floor(seconds % 60)} s`;
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** "example.com" of "https://www.example.com/a". Empty for anything that is not a web address. */
export function hostOf(url: string) {
  if (!/^https?:\/\//i.test(url)) return "";
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

/** The two lines of the badge: what was just done, and what is happening now. */
export function liveLines(run: Run, steps: Step[]) {
  if (run.endedAt !== null) {
    const ended = { failed: "Failed", stopped: "Stopped" } as const;
    return {
      before: ended[run.status as keyof typeof ended] ?? "Replied",
      now: run.result,
    };
  }
  const asked = { before: run.task, now: "" };
  if (run.stopping) return { ...asked, now: "Stopping" };
  if (run.status === "waiting")
    return {
      before: "Needs your yes",
      now: waitingIn(steps)?.title ?? "Waiting for your yes",
    };
  if (run.status === "queued") return { ...asked, now: "Sending" };

  const current = steps.findLast((s) => s.status === "running");
  const done = steps.findLast((s) => s.status !== "running" && s !== current);
  return {
    before: done ? (kindOf(done).did ?? done.title) : run.task,
    now:
      !current || current.kind === "progress"
        ? current?.draft
          ? "Writing the answer"
          : "Thinking"
        : (kindOf(current).doing ?? current.title),
  };
}

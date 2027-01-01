// How far a card is. The whiteboard and the dialog both ask here, so they always say the same.
import type { Card } from "./types.ts";

export const STATUS: Record<Card["status"], string> = {
  ready: "Waiting",
  in_progress: "In progress",
  checking: "Being checked",
  delivering: "Handing in",
  done: "Done",
  needs_approval: "Needs your OK",
  blocked: "Blocked",
  failed: "Failed",
};

/** 0 to 1: how many of its points are checked. */
export function progressOf({ status, doneWhen }: Card): number {
  if (status === "done") return 1;
  if (!doneWhen.length) return 0;
  return doneWhen.filter((point) => point.done).length / doneWhen.length;
}

/** Open cards first, the newest on top. Finished ones after them. */
export const inOrder = (cards: Card[]): Card[] =>
  [...cards].sort(
    (a, b) =>
      Number(a.status === "done") - Number(b.status === "done") ||
      b.createdAt - a.createdAt,
  );

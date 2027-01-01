// One card on the whiteboard, as the web app sends it. Contract: Board in shared/board.schema.json
import { z } from "zod";

export const Card = z.object({
  id: z.string(),
  title: z.string(),
  goal: z.string(),
  doneWhen: z.array(z.object({ text: z.string(), done: z.boolean() })),
  /** milliseconds since 1970 */
  deadline: z.number().nullable(),
  status: z.enum([
    "ready",
    "in_progress",
    "checking",
    "delivering",
    "done",
    "needs_approval",
    "blocked",
    "failed",
  ]),
  /** why it is blocked, or why it failed */
  reason: z.string().nullable(),
  /** the agent on it. null: it waits for one */
  owner: z.string().nullable(),
  /** which kind of agent fits */
  forRole: z.string(),
  madeBy: z.string().nullable(),
  createdAt: z.number(),
});
/** Oldest first. */
export const Board = z.array(Card);
export type Card = z.infer<typeof Card>;

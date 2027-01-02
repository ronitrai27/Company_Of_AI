// What the side panel shows, as shared/activity.schema.json describes it. All times are milliseconds since 1970.
import { z } from "zod";

const time = z.number().nullable();

export const Session = z.object({
  id: z.string(),
  title: z.string(),
  createdAt: z.number(),
  open: z.boolean(),
});

/** One piece of work: the answer to a message, or a job in the background. */
export const Run = z.object({
  id: z.string(),
  sessionId: z.string().nullable(),
  kind: z.enum(["chat", "background"]),
  title: z.string(),
  task: z.string(),
  status: z.enum(["queued", "running", "waiting", "done", "failed", "stopped"]),
  result: z.string(),
  tokensIn: z.number(),
  tokensOut: z.number(),
  usd: z.number(),
  stopping: z.boolean(),
  createdAt: z.number(),
  startedAt: time,
  endedAt: time,
});

/** An action that needs, or needed, your yes. Saved for good in the trace. */
export const Approval = z.object({
  id: z.string(),
  status: z.enum(["waiting", "accepted", "rejected", "expired", "cancelled"]),
  /** exactly what goes to the app */
  args: z.record(z.string(), z.unknown()),
  /** what is behind the ids in it */
  about: z.string(),
  askedAt: z.number(),
  decidedAt: time,
});

/** One line of a run: what the agent decided (place 0), or a tool it used. */
export const Step = z.object({
  runId: z.string(),
  turn: z.number(),
  place: z.number(),
  kind: z.enum(["progress", "tool"]),
  title: z.string(),
  tool: z.string().nullable(),
  status: z.enum(["queued", "running", "waiting", "done", "failed", "stopped"]),
  approval: Approval.nullable(),
  input: z.unknown(),
  output: z.string().nullable(),
  links: z.array(z.object({ title: z.string(), url: z.string() })),
  tries: z.number(),
  /** what the model tells about its reasoning: a summary, OpenAI keeps the rest to itself */
  reasoning: z.string(),
  /** the answer so far, while it is being written */
  draft: z.string(),
  tokensIn: z.number(),
  tokensOut: z.number(),
  /** part of tokensOut */
  tokensThinking: z.number(),
  startedAt: time,
  endedAt: time,
});

/** A piece of text the moment a model writes it. `at`: at which character it belongs, 0 starts again. */
export const Words = z.object({
  run: z.string(),
  turn: z.number(),
  part: z.enum(["reasoning", "draft"]),
  at: z.number(),
  text: z.string(),
});

/** The agents at work right now, by id. */
export const AtWork = z.array(z.string());

export const Snapshot = z.object({
  sessions: z.array(Session),
  runs: z.array(Run),
  steps: z.array(Step),
  agents: AtWork,
});

/** The chat answer this user is waiting for, for the badge at the top. */
export const Live = z
  .object({ agent: z.string(), run: Run, steps: z.array(Step) })
  .nullable();

/** The newest background work that is done, so its agent can jump when there is a new one. */
export const Finished = z
  .object({ agent: z.string(), endedAt: z.number() })
  .nullable();

/** The newest file an agent put into the Vault, so it can carry it there in the office when there is a new one. */
export const Filed = z
  .object({ agent: z.string(), name: z.string(), savedAt: z.number() })
  .nullable();

/** The newest email an agent attached a Vault file to, so it can fetch the file in the office when there is a new one. */
export const Taken = z
  .object({ agent: z.string(), takenAt: z.number() })
  .nullable();

export type Taken = z.infer<typeof Taken>;
export type Live = z.infer<typeof Live>;
export type Finished = z.infer<typeof Finished>;
export type Filed = z.infer<typeof Filed>;
export type Session = z.infer<typeof Session>;
export type Run = z.infer<typeof Run>;
export type Approval = z.infer<typeof Approval>;
export type Step = z.infer<typeof Step>;
export type Words = z.infer<typeof Words>;
export type Snapshot = z.infer<typeof Snapshot>;

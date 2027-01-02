// One entry of the audit log, and how it reads. Used by the page, the search and the export, so they always agree.
// Contract: shared/audit.schema.json
import { kindOf, OTHER } from "../activity/stepKinds.ts";
import { modelName, VOICES } from "../agent/options.ts";
import { APPS } from "../connections/apps.ts";
import { APP_TOOLS, toolName } from "../connections/tools.ts";
import type { Settings } from "../settings/options.ts";

/** What the founder does that is worth keeping. Agents' actions carry the name of their tool. */
export type FounderAction =
  | "settings.changed"
  | "agent.changed"
  | "agent.laid_off"
  | "agent.hired"
  | "app.connected"
  | "app.disconnected"
  | "app.tools"
  | "approval.accepted"
  | "approval.rejected";

/** Without `from` and `to` we only keep that it changed. */
export type Change = { what: string; from?: unknown; to?: unknown };

export type Detail = {
  agent?: string;
  name?: string;
  app?: string | null;
  account?: string;
  on?: string[];
  off?: string[];
  changes?: Change[];
  kind?: string | null;
  tool?: string;
  /** [label, words]: who it went to, which file or page */
  about?: [string, string][];
};

export const TYPES = {
  work: "Agent work",
  refused: "Refused",
  apps: "Apps",
  agents: "Agents",
  settings: "Settings",
};
export type EntryType = keyof typeof TYPES;

export type Entry = {
  seq: number;
  at: number;
  /** "unknown": a call for a run this company doesn't have */
  by: "you" | "agent" | "unknown";
  /** the agent's slug and name, or your name */
  slug: string | null;
  name: string;
  type: EntryType;
  action: string;
  refused: boolean;
  reason: string;
  detail: Detail;
  /** the work an agent did it for. No title: it belongs to someone else's chat */
  run: { title: string | null; session: string | null } | null;
};

export type Filter = {
  q: string;
  who?: string;
  type?: EntryType;
  from?: string;
  before?: number;
  after?: number;
};

const money = (v: unknown) => `$${v}`;
const plain = (v: unknown) => String(v);
const onOff = (v: unknown) => (v ? "On" : "Off");
const MODE: Record<string, string> = {
  allow: "Allow",
  ask: "Ask me",
  never: "Never",
};
const mode = (v: unknown) => MODE[String(v)] ?? String(v);

/** The name of each setting on the settings page, and how to write its value. */
export const SETTING: Record<
  keyof Settings | "approvalDays",
  [string, (v: unknown) => string]
> = {
  paused: ["Pause all agents", onOff],
  timeZone: ["Time zone", plain],
  quietHours: ["Quiet hours", onOff],
  quietFrom: ["Quiet hours start", plain],
  quietTo: ["Quiet hours end", plain],
  unclear: [
    "When a request is unclear",
    (v) => (v === "ask" ? "Ask me" : "Make a guess"),
  ],
  monthlyUsd: ["Monthly budget", money],
  dailyUsd: ["Daily budget", money],
  warnAt: ["Tell me early", (v) => `${v}%`],
  computerMinutes: ["Computer time per day", (v) => `${v} min`],
  whenStuck: [
    "If an agent is still stuck",
    (v) => (v === "me" ? "Ask me" : "Ask the Manager"),
  ],
  drafts: ["Write drafts", mode],
  edits: ["Update your apps", mode],
  send: ["Send messages", mode],
  post: ["Post in public", mode],
  signup: ["Create accounts", mode],
  spend: ["Spend money", mode],
  delete: ["Delete things", mode],
  approvalHours: [
    "Requests wait for",
    (v) => (v === 24 ? "1 day" : `${v} hours`),
  ],
  // its name before 2026-12-31: old entries still have it
  approvalDays: ["Requests wait for", (v) => `${v} days`],
  blockedSites: [
    "Blocked websites",
    (v) => (Array.isArray(v) && v.length ? v.join(", ") : "None"),
  ],
};

const voice = (v: unknown) => {
  const found = VOICES.find((o) => o.id === v);
  return found ? `${found.name} (${found.note})` : String(v);
};
const AGENT: Record<string, [string, (v: unknown) => string]> = {
  name: ["Name", plain],
  voice: ["Voice", voice],
  depth: ["Research mode", plain],
  model: ["Conversational model", (v) => modelName(String(v))],
  workModel: [
    "Execution model",
    (v) => (v ? modelName(String(v)) : "Same as conversational model"),
  ],
  instructions: ["Extra instructions", plain],
};

const appName = (slug?: string | null) =>
  APPS.find((a) => a.slug === slug)?.name ?? slug ?? "";
const toolLabel = (tool: string) => {
  const kind = kindOf({ kind: "tool", tool });
  return toolName(tool) ?? (kind === OTHER ? tool : kind.name);
};
const sentence = (text: string) =>
  text && `${text[0].toUpperCase()}${text.slice(1)}`;

/** Tools that reach other people, or can't be undone. */
const RISKY = new Set(
  Object.values(APP_TOOLS)
    .flat()
    .filter((group) => ["send", "post", "delete"].includes(group.kind))
    .flatMap((group) => Object.keys(group.tools)),
);

export type Story = {
  /** "changed" */
  did: string;
  /** what it was about, in bold: "Send messages" */
  what: string;
  /** the small line below */
  more: string;
  badge?: "Refused" | "Sensitive";
  /** what a click opens: [name, text] */
  lines: [string, string][];
};

/** An entry in words. `did` and `what` follow the name: "Sara" "read" "Gmail". */
export function storyOf(entry: Entry): Story {
  const { action, detail, reason, refused, run } = entry;
  const app = appName(detail.app);
  const task: [string, string][] = run?.title ? [["Task", run.title]] : [];

  if (refused) {
    const tool = toolLabel(action);
    return {
      did: "was refused",
      what: tool,
      more: sentence(reason.replace(action, `"${tool}"`)),
      badge: "Refused",
      lines: [
        ...(app ? [["App", app] as [string, string]] : []),
        ...(detail.about ?? []),
        ...task,
      ],
    };
  }

  switch (action as FounderAction) {
    case "settings.changed": {
      const changes = detail.changes ?? [];
      const lines = linesOf(changes, SETTING);
      const pause =
        changes.length === 1 && changes[0].what === "paused" && changes[0];
      return {
        ...(pause
          ? { did: pause.to ? "paused" : "restarted", what: "all agents" }
          : changes.length === 1
            ? { did: "changed", what: lines[0][0] }
            : { did: "changed", what: `${changes.length} settings` }),
        more: pause ? "" : shortOf(lines),
        badge: changes.some((c) => c.to === "allow") ? "Sensitive" : undefined,
        lines,
      };
    }
    case "agent.changed": {
      const lines = linesOf(detail.changes ?? [], AGENT);
      return {
        did: "changed",
        what: detail.name ?? "",
        more: shortOf(lines),
        lines,
      };
    }
    case "agent.laid_off":
      return {
        did: "laid off",
        what: detail.name ?? "",
        more: "Their open tasks were cancelled",
        lines: [],
      };
    case "agent.hired":
      return { did: "hired", what: detail.name ?? "", more: "", lines: [] };
    case "app.connected":
      return {
        did: "connected",
        what: app,
        more: "For the whole company",
        badge: "Sensitive",
        lines: [],
      };
    case "app.disconnected":
      return {
        did: "disconnected",
        what: app,
        more: "No agent can use it now",
        lines: [],
      };
    case "approval.accepted":
    case "approval.rejected":
      return {
        did: action === "approval.accepted" ? "accepted" : "rejected",
        what: toolLabel(detail.tool ?? ""),
        more: run?.title ?? "",
        lines: task,
      };
    case "app.tools": {
      const { on = [], off = [] } = detail;
      const both = on.length > 0 && off.length > 0;
      const count = on.length + off.length;
      const lines: [string, string][] = [];
      if (on.length) lines.push(["Switched on", on.map(toolLabel).join(", ")]);
      if (off.length)
        lines.push(["Switched off", off.map(toolLabel).join(", ")]);
      const verb = both
        ? "changed"
        : on.length
          ? "switched on"
          : "switched off";
      return {
        did: `${verb} ${count} ${app} ${count === 1 ? "tool" : "tools"} for`,
        what: detail.name ?? "",
        more: both ? shortOf(lines) : lines[0]?.[1],
        badge: on.some((tool) => RISKY.has(tool)) ? "Sensitive" : undefined,
        lines,
      };
    }
  }

  const reading = detail.kind === "read";
  const about = detail.about ?? [];
  // the small line: "To a@b.com · Files report.pdf". An address or an id is only for the opened entry
  const said = about
    .filter(([name]) => name !== "Link" && name !== "Id")
    .map(([name, text]) => (name === "Name" ? text : `${name} ${text}`))
    .join(" · ");
  return {
    did: reading ? "read" : "used",
    what: reading ? app : toolLabel(action),
    more: said || (run?.title ?? (reading ? "" : app)),
    lines: [
      ...about,
      ...(reading
        ? ([["First tool", toolLabel(action)]] as [string, string][])
        : []),
      ...task,
    ],
  };
}

const shortOf = (lines: [string, string][]) =>
  lines.length === 1
    ? lines[0][1]
    : lines.map(([name, text]) => `${name}: ${text}`).join(" · ");

const linesOf = (
  changes: Change[],
  names: Record<string, [string, (v: unknown) => string]>,
) =>
  changes.map(({ what, from, to }): [string, string] => {
    const [name, write] = names[what] ?? [what, plain];
    return [
      name,
      to === undefined ? "Changed" : `${write(from)} → ${write(to)}`,
    ];
  });

/** Only what is different. */
export const changesOf = (
  before: Record<string, unknown>,
  after: Record<string, unknown>,
): Change[] =>
  Object.keys(after)
    .filter((k) => JSON.stringify(before[k]) !== JSON.stringify(after[k]))
    .map((what) => ({ what, from: before[what], to: after[what] }));

/** Every word has to be somewhere in the entry, as the page shows it. */
export function fits(entry: Entry, q: string) {
  const { did, what, more, badge, lines } = storyOf(entry);
  const who = entry.by === "you" ? `you ${entry.name}` : entry.name;
  const text = [who, did, what, more, badge, ...lines.flat()]
    .join(" ")
    .toLowerCase();
  return q
    .toLowerCase()
    .split(/\s+/)
    .every((word) => text.includes(word));
}

/** A cell that starts like a formula would run in Excel, so it gets a ' in front. */
const cell = (value: string | number) =>
  `"${String(value)
    .replace(/^[=+\-@\t\r]/, "'$&")
    .replaceAll('"', '""')}"`;

export const csvOf = (entries: Entry[]) =>
  [
    ["Entry", "Time (UTC)", "Who", "What", "Details", "Result"],
    ...entries.map((e) => {
      const { did, what, more } = storyOf(e);
      return [
        e.seq,
        new Date(e.at).toISOString(),
        e.name,
        `${did} ${what}`,
        more,
        e.refused ? "Refused" : "Done",
      ];
    }),
  ]
    .map((row) => row.map(cell).join(","))
    .join("\r\n");

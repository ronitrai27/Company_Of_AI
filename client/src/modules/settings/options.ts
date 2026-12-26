// What a company can set for its agents, what it starts with, and what is allowed.
// Used by the browser (the settings page) and the server (to check what it is sent).
// Contract: shared/company-settings.schema.json

export type Settings = {
  paused: boolean;
  timeZone: string;
  quietHours: boolean;
  quietFrom: string;
  quietTo: string;
  unclear: "ask" | "assume";
  monthlyUsd: number;
  dailyUsd: number;
  warnAt: number;
  computerMinutes: number;
  retries: number;
  fixRounds: number;
  whenStuck: "manager" | "me";
  drafts: "allow" | "ask" | "never";
  edits: "allow" | "ask" | "never";
  send: "ask" | "never";
  post: "ask" | "never";
  signup: "ask" | "never";
  spend: "ask" | "never";
  delete: "ask" | "never";
  approvalDays: number;
  blockedSites: string[];
};
export type Problems = Partial<Record<keyof Settings, string>>;

/** Starting guesses, to be tuned once we have measured real tasks. */
export const DEFAULTS: Settings = {
  paused: false,
  timeZone: "UTC",
  quietHours: true,
  quietFrom: "22:00",
  quietTo: "08:00",
  unclear: "ask",
  monthlyUsd: 100,
  dailyUsd: 5,
  warnAt: 80,
  computerMinutes: 60,
  retries: 2,
  fixRounds: 2,
  whenStuck: "manager",
  drafts: "allow",
  edits: "allow",
  send: "ask",
  post: "ask",
  signup: "ask",
  spend: "ask",
  delete: "ask",
  approvalDays: 3,
  blockedSites: [],
};

/** Smallest and largest value. */
export const LIMITS = {
  monthlyUsd: [1, 10000],
  dailyUsd: [0.5, 1000],
  warnAt: [50, 95],
  computerMinutes: [0, 600],
  retries: [0, 5],
  fixRounds: [1, 5],
} satisfies Partial<Record<keyof Settings, [number, number]>>;
export type NumberKey = keyof typeof LIMITS;

const CHOICES = {
  unclear: ["ask", "assume"],
  whenStuck: ["manager", "me"],
  drafts: ["allow", "ask", "never"],
  edits: ["allow", "ask", "never"],
  send: ["ask", "never"],
  post: ["ask", "never"],
  signup: ["ask", "never"],
  spend: ["ask", "never"],
  delete: ["ask", "never"],
  approvalDays: [1, 3, 7],
} satisfies Partial<Record<keyof Settings, unknown[]>>;

const SITES_MAX = 100;
const TIME = /^([01]\d|2[0-3]):[0-5]\d$/;
const SITE = /^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]$/;

/** "https://WWW.Example.com/page" and "example.com" become one "example.com". */
export const cleanSites = (lines: string[]) => [
  ...new Set(
    lines
      .map((line) =>
        line
          .trim()
          .toLowerCase()
          .replace(/^[a-z]+:\/\//, "")
          .replace(/^www\./, "")
          .replace(/[/?#:].*$/, ""),
      )
      .filter(Boolean),
  ),
];

function isTimeZone(value: string) {
  try {
    new Intl.DateTimeFormat("en", { timeZone: value });
    return true;
  } catch {
    return false;
  }
}

/** What the user has to fix, per field. Empty when everything is fine. */
export function problemsOf(s: Settings): Problems {
  const found: Problems = {};
  for (const [key, [min, max]] of Object.entries(LIMITS)) {
    const value = s[key as NumberKey];
    const money = key.endsWith("Usd");
    if (!Number.isFinite(value) || value < min || value > max)
      found[key as NumberKey] = `Choose from ${min} to ${max}.`;
    else if (!money && !Number.isInteger(value))
      found[key as NumberKey] = "Use a whole number.";
  }
  if (!found.dailyUsd && s.dailyUsd > s.monthlyUsd)
    found.dailyUsd = "This is more than the monthly budget.";

  if (!isTimeZone(s.timeZone)) found.timeZone = "Choose a time zone.";
  if (!TIME.test(s.quietFrom)) found.quietFrom = "Choose a start time.";
  if (!TIME.test(s.quietTo)) found.quietTo = "Choose an end time.";
  else if (s.quietHours && s.quietFrom === s.quietTo)
    found.quietTo = "Start and end can't be the same.";

  const sites = cleanSites(s.blockedSites);
  const wrong = sites.find((site) => site.length > 253 || !SITE.test(site));
  if (wrong)
    found.blockedSites = `"${wrong.slice(0, 40)}" is not a website address.`;
  else if (sites.length > SITES_MAX)
    found.blockedSites = `Up to ${SITES_MAX} websites.`;
  return found;
}

/** Checks something from outside. Returns null unless it is complete and valid. */
export function parseSettings(body: unknown): Settings | null {
  if (!body || typeof body !== "object") return null;
  const s = Object.fromEntries(
    Object.keys(DEFAULTS).map((key) => [
      key,
      (body as Record<string, unknown>)[key],
    ]),
  ) as Settings;

  const sameTypes = (Object.keys(DEFAULTS) as (keyof Settings)[]).every(
    (key) => typeof s[key] === typeof DEFAULTS[key],
  );
  const knownChoices = Object.entries(CHOICES).every(([key, allowed]) =>
    (allowed as unknown[]).includes(s[key as keyof Settings]),
  );
  if (
    !sameTypes ||
    !knownChoices ||
    !Array.isArray(s.blockedSites) ||
    !s.blockedSites.every((site) => typeof site === "string") ||
    Object.keys(problemsOf(s)).length > 0
  )
    return null;
  return { ...s, blockedSites: cleanSites(s.blockedSites) };
}

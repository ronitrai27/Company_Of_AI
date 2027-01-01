// When something happened, in the reader's own time zone: days for the list, and short times for each entry.

export const SINCE = [
  { id: "any", name: "Any date" },
  { id: "today", name: "Today" },
  { id: "week", name: "Last 7 days" },
  { id: "month", name: "Last 30 days" },
] as const;
export type Since = (typeof SINCE)[number]["id"];

const DAYS = { today: 0, week: 6, month: 29 };

/** Midnight at the start of today or of an earlier day. Days are counted on the calendar, so a clock change is no problem. */
const midnight = (now: number, daysAgo: number) => {
  const day = new Date(now);
  day.setHours(0, 0, 0, 0);
  day.setDate(day.getDate() - daysAgo);
  return day.getTime();
};

/** The first moment that counts, or nothing for any date. */
export const startOf = (since: Since, now = Date.now()) =>
  since === "any"
    ? undefined
    : new Date(midnight(now, DAYS[since])).toISOString();

const dayName = (at: number, now: number) => {
  if (at >= midnight(now, 0)) return "Today";
  if (at >= midnight(now, 1)) return "Yesterday";
  const sameYear = new Date(at).getFullYear() === new Date(now).getFullYear();
  return new Intl.DateTimeFormat("en", {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: sameYear ? undefined : "numeric",
  }).format(at);
};

/** Newest day first, in the order the entries came. */
export function byDay<T extends { at: number }>(entries: T[], now: number) {
  const days: { day: string; entries: T[] }[] = [];
  for (const entry of entries) {
    const day = dayName(entry.at, now);
    if (days.at(-1)?.day === day) days.at(-1)?.entries.push(entry);
    else days.push({ day, entries: [entry] });
  }
  return days;
}

/** "4 min ago" today, "9:35 AM" on other days. */
export function shortTime(at: number, now: number) {
  if (at < midnight(now, 0))
    return new Intl.DateTimeFormat("en", { timeStyle: "short" }).format(at);
  const minutes = Math.floor((now - at) / 60_000);
  if (minutes < 1) return "Just now";
  return minutes < 60
    ? `${minutes} min ago`
    : `${Math.floor(minutes / 60)} hr ago`;
}

export const exactTime = (at: number) =>
  new Intl.DateTimeFormat("en", {
    dateStyle: "full",
    timeStyle: "medium",
  }).format(at);

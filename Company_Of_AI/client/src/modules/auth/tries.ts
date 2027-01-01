// Slows down password guessing: five tries, then a wait that doubles each time, up to 15 minutes.
// In this process only: enough for one server.
const FREE = 5;
const LONGEST = 15 * 60_000;
const MOST_CALLERS = 10_000;

const tries = new Map<string, { count: number; until: number }>();

/** Behind a proxy the last address is the one the proxy saw itself; the ones before it can be made up. */
export const callerOf = (headers: Headers) =>
  headers.get("x-forwarded-for")?.split(",").at(-1)?.trim() || "direct";

/** Counts a try before the password is checked, so many at once don't slip through. False: wait first. */
export function mayTry(caller: string, now = Date.now()) {
  const { count, until } = tries.get(caller) ?? { count: 0, until: 0 };
  if (now < until) return false;
  const wait =
    count + 1 < FREE ? 0 : Math.min(1000 * 2 ** (count + 1 - FREE), LONGEST);
  tries.delete(caller); // set again below, so the oldest caller is always first
  tries.set(caller, { count: count + 1, until: now + wait });
  if (tries.size > MOST_CALLERS)
    tries.delete(tries.keys().next().value as string);
  return true;
}

export const forget = (caller: string) => tries.delete(caller);

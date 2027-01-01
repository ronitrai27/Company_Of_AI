// Was somebody called? "Hey ROX", "Hey Manager". Speech to text often writes a name differently ("hey rocks", "hey Rhea"), so
// words are compared by how they sound. No name is special here: they come from the team, with the names the user gave.
// In the middle of a sentence a name only counts after a hey: names come up in normal talk too.
import type { AgentId } from "@/modules/office/agents";

export type Callable = { id: AgentId; name: string; job: string };

const HEY = new Set(
  "hey hay hei heya hi hii hello helo हे हेय हाय हैलो हेलो अरे".split(" "),
);

// Speech to text likes real words, so the hey and a name often come as one: "hirox" for "hey ROX". At the start of a
// sentence there can be less left of the hey: "xerox", "area" for "hey Riya", or only "rocks"
const GLUED = ["hello", "helo", "hey", "hay", "hai", "hee", "hi", "he"];
const GLUED_FIRST = ["xe", "ze", "a", "e", ""];
const MAYBE_HEY = new Set(["he", "yah", "ay", "eh"]);
/** After a name at the start of a sentence: somebody is talked about, not called. */
const ABOUT = new Set(
  "and or is was are has had will would said says went told of for in on the".split(
    " ",
  ),
);

const plain = (text: string) => text.toLowerCase().replace(/[.,!?]/g, "");

/** Letters that sound the same become the same: "Rocks" and "ROX" are both "roks". */
export function sound(text: string) {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^\p{L}\p{M}\p{N}]/gu, "")
    .replace(/x+/g, "ks")
    .replace(/ph/g, "f")
    .replace(/ck|q|c(?![eih])/g, "k")
    .replace(/z|c(?=[ei])/g, "s")
    .replace(/w/g, "v")
    .replace(/(?<=.)h/g, "")
    .replace(/ea$/, "ia") // "Rhea" and "Riya"
    .replace(/ee|ea|y/g, "i")
    .replace(/(.)\1+/g, "$1");
}

/** How many letters have to change to make one into the other. */
function distance(a: string, b: string) {
  let row = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const next = [i];
    for (let j = 1; j <= b.length; j++)
      next[j] = Math.min(
        row[j] + 1,
        next[j - 1] + 1,
        row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1),
      );
    row = next;
  }
  return row[b.length];
}

/** 0: the same. Null: something else. */
function off(heard: string, wanted: string) {
  if (!heard || heard[0] !== wanted[0]) return null;
  const allowed = wanted.length <= 2 ? 0 : wanted.length <= 5 ? 1 : 2;
  const by = distance(heard, wanted);
  return by <= allowed ? by : null;
}

/** The name right after a hey. "He" may be a hey too, but only before exactly that name. */
function afterHey(words: string[], at: number, name: string) {
  const wanted = sound(name);
  const hey = plain(words[at]);
  const maybe = MAYBE_HEY.has(hey);
  if (!HEY.has(hey) && !maybe) return null;
  let best: { by: number; end: number } | null = null;
  // "product manager" is two words, and GTM can arrive as "G T M"
  for (let end = at + 2; end <= Math.min(at + 5, words.length); end++) {
    const by = off(sound(words.slice(at + 1, end).join("")), wanted);
    // more words than the name has, like "hey man are", have to come closer to "manager"
    const most = end - at - 1 > name.trim().split(/\s+/).length ? 1 : 2;
    if (by === null || by > (maybe ? 0 : most)) continue;
    if (!best || by <= best.by) best = { by, end };
  }
  return best;
}

/** The hey and the name as one word, or the name as the first word. Only exactly that name. */
function inOneWord(words: string[], at: number, name: string, done: boolean) {
  const wanted = sound(name);
  if (wanted.length < 3) return null;
  for (let end = at + 1; end <= Math.min(at + 3, words.length); end++) {
    const word = plain(words.slice(at, end).join(""));
    const has = (hey: string) =>
      word.startsWith(hey) && sound(word.slice(hey.length)) === wanted;
    // without a real hey the next word decides, so wait for it
    const next = words[end] ? !ABOUT.has(plain(words[end])) : done;
    if (GLUED.some(has) || (at === 0 && next && GLUED_FIRST.some(has)))
      return { by: 0, end };
  }
  return null;
}

/** Who was called, and what was said after the name. `used`: how many words that took, from the start.
 *  `done`: the sentence is over, no more words will come. */
export function findCall(heard: string, team: Callable[], done = true) {
  const words = heard.trim().split(/\s+/);
  let best: { who: Callable; by: number; at: number; end: number } | null =
    null;
  for (let at = 0; at < words.length; at++)
    for (const who of team)
      for (const name of [who.name, who.job]) {
        const found =
          afterHey(words, at, name) ?? inOneWord(words, at, name, done);
        if (!found) continue;
        const long = found.end - at;
        if (
          !best ||
          found.by < best.by ||
          (found.by === best.by && long > best.end - best.at)
        )
          best = { who, at, ...found };
      }
  if (!best) return null;
  // "Hey ROX manager": the role belongs to the call too
  let used = best.end;
  for (const wanted of [best.who.name, best.who.job].map(sound))
    for (let end = used + 1; end <= Math.min(used + 3, words.length); end++)
      if (sound(words.slice(used, end).join("")) === wanted) used = end;
  return { id: best.who.id, used, rest: restOf(words, used) };
}

/** What is left after the first `used` words. */
export const restOf = (words: string[], used: number) =>
  words
    .slice(used)
    .join(" ")
    .replace(/^[\s.,!?]+/, "");

// Fuzzy search on app names. It forgives missing spaces, short forms and typing mistakes:
// "gdrive", "qb" and "gmial" find Google Drive, QuickBooks and Gmail.

const plain = (text: string) => text.toLowerCase().replace(/[^a-z0-9]/g, "");

/** Best matches first. An empty search gives everything back in its own order. */
export function searchByName<T extends { name: string }>(
  items: T[],
  typed: string,
): T[] {
  const query = plain(typed);
  if (!query) return typed.trim() ? [] : items;
  return items
    .map((item) => ({ item, rank: rankOf(plain(item.name), query) }))
    .filter(({ rank }) => rank < NO_MATCH)
    .sort((a, b) => a.rank - b.rank)
    .map(({ item }) => item);
}

const NO_MATCH = 4;

function rankOf(name: string, query: string) {
  if (name.startsWith(query)) return 0;
  if (name.includes(query)) return 1;
  if (isShortForm(name, query)) return 2;
  // One mistake for a word of four letters, two for a long one. Shorter ones would match anything.
  const allowed = query.length < 4 ? 0 : query.length < 8 ? 1 : 2;
  return allowed && mistakes(name, query) <= allowed ? 3 : NO_MATCH;
}

/** Same first letter, then the other letters in the right order: "qb" for "quickbooks". */
function isShortForm(name: string, query: string) {
  if (name[0] !== query[0]) return false;
  let at = 0;
  for (const letter of query) {
    at = name.indexOf(letter, at) + 1;
    if (!at) return false;
  }
  return true;
}

/**
 * How many letters are wrong, missing, extra or swapped, compared with the part of the name that fits best
 * (edit distance). Each row of the table adds one letter of the query, each column one letter of the name.
 */
function mistakes(name: string, query: string) {
  let before: number[] = [];
  let last = new Array<number>(name.length + 1).fill(0); // zeros: the match may start anywhere in the name
  for (let q = 1; q <= query.length; q++) {
    const row = [q];
    for (let n = 1; n <= name.length; n++) {
      const wrong = query[q - 1] === name[n - 1] ? 0 : 1;
      row[n] = Math.min(last[n - 1] + wrong, last[n] + 1, row[n - 1] + 1);
      const swapped =
        q > 1 &&
        n > 1 &&
        query[q - 1] === name[n - 2] &&
        query[q - 2] === name[n - 1];
      if (swapped) row[n] = Math.min(row[n], before[n - 2] + 1);
    }
    before = last;
    last = row;
  }
  return Math.min(...last);
}

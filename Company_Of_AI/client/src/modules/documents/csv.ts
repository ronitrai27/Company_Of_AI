import { MAX_CHARS } from "./limits";
import { ReadError } from "./read";

/** Repeat the headings so each row still makes sense on its own. */
export function csvText(source: string): string {
  let separator = "";
  let headings: string[] = [];
  let row: string[] = [];
  let text = "";
  let start = 0;
  let quoted = false;

  for (let i = 0; i <= source.length; i++) {
    const c = source[i];
    if (c === '"' && (i === start || quoted)) {
      if (quoted && source[i + 1] === '"') i++;
      else quoted = !quoted;
      continue;
    }
    if (quoted) continue;

    // The first separator outside quotes sets the dialect for the file.
    if (!separator && (c === "," || c === ";")) separator = c;
    if (c !== separator && c !== "\n" && c !== "\r" && c !== undefined)
      continue;

    const cell = source.slice(start, i).trim();
    row.push(
      cell.startsWith('"') ? cell.slice(1, -1).replaceAll('""', '"') : cell,
    );
    if (c === "\r" && source[i + 1] === "\n") i++;
    start = i + 1;
    if (c === separator) {
      if (row.length > MAX_CHARS)
        throw new ReadError("This CSV has too many columns.");
      continue;
    }

    if (row.some(Boolean)) {
      if (!headings.length) headings = row;
      else {
        let first = true;
        for (const [column, value] of row.entries()) {
          if (!value) continue;
          const label = headings[column] || `Column ${column + 1}`;
          text += `${first ? "\n" : ", "}${label}: ${value}`;
          first = false;
          if (text.length > MAX_CHARS + 1) return text;
        }
      }
    }
    row = [];
  }
  if (quoted)
    throw new ReadError(
      "A quoted cell in this CSV is missing its closing quote.",
    );
  return text || headings.join(", ");
}

// Turns the loose pieces of text on a PDF page into lines a person would read, and spots text that is nonsense.
import type { PDFPageProxy } from "pdfjs-dist";

type Piece = {
  text: string;
  x: number; // left edge
  y: number; // baseline, from the top of the page
  end: number; // right edge
  size: number; // letter height
  /** runs left to right on a level line; other pieces are only joined, never measured */
  level: boolean;
  breaks: boolean; // PDF.js says the line ends here
};

export async function pageText(
  page: PDFPageProxy,
  { Util }: typeof import("pdfjs-dist"),
): Promise<string> {
  const viewport = page.getViewport({ scale: 1 }); // turns a turned page upright
  const { items } = await page.getTextContent();
  const pieces: Piece[] = [];
  for (const item of items) {
    if (!("str" in item)) continue;
    const [a, b, c, d, x, y] = Util.transform(
      viewport.transform,
      item.transform,
    );
    pieces.push({
      text: item.str,
      x,
      y,
      end: x + item.width,
      size: Math.hypot(c, d) || Math.hypot(a, b) || 10,
      level: item.dir === "ltr" && a > 0 && Math.abs(b) < a * 0.1,
      breaks: item.hasEOL,
    });
  }
  const ordered = jumbled(pieces) ? inReadingOrder(pieces) : pieces;
  const fields = await formFields(page);
  return [joined(ordered), fields].filter(Boolean).join("\n\n");
}

/** Pieces to lines. A wide gap inside a line is a table cell or a tab, so it gets a " | ". */
function joined(pieces: Piece[]): string {
  let out = "";
  let last: Piece | null = null; // the last piece with something in it
  let ended = false;
  for (const piece of pieces) {
    if (piece.text.trim()) {
      if (last) out += between(last, piece, ended, /\s$/.test(out));
      out += piece.text;
      last = piece;
      ended = false;
    } else if (piece.text && last && !/\s$/.test(out)) out += " ";
    if (piece.breaks) ended = true;
  }
  return out;
}

function between(a: Piece, b: Piece, ended: boolean, spaced: boolean) {
  if (!a.level || !b.level) return ended ? "\n" : "";
  const size = Math.max(a.size, b.size);
  const down = b.y - a.y;
  const gap = b.x - a.end;
  if (Math.abs(down) > size * 0.6 || gap < -size)
    return down > size * 2 || down < -size ? "\n\n" : "\n";
  if (gap > size * 1.8) return " | ";
  return gap > size * 0.18 && !spaced ? " " : "";
}

/** Some programs write a page in no useful order. Then the lines keep jumping up again. */
function jumbled(pieces: Piece[]): boolean {
  const level = pieces.filter((p) => p.level && p.text.trim());
  let moves = 0;
  let ups = 0;
  for (let i = 1; i < level.length; i++) {
    const down = level[i].y - level[i - 1].y;
    if (Math.abs(down) < level[i].size * 0.6) continue;
    moves++;
    if (down < 0) ups++;
  }
  return ups >= 4 && ups / moves > 0.25;
}

/** Top to bottom, left to right. Columns of running text are read one after the other. */
function inReadingOrder(pieces: Piece[]): Piece[] {
  const level = pieces.filter((p) => p.level && p.text.trim());
  const rest = pieces.filter((p) => !p.level);
  return [...(level.length ? columns(level).flatMap(rows) : []), ...rest];
}

function columns(pieces: Piece[]): Piece[][] {
  const left = Math.min(...pieces.map((p) => p.x));
  const right = Math.max(...pieces.map((p) => p.end));
  const byStart = [...pieces].sort((a, b) => a.x - b.x);
  let reach = left;
  for (const [i, piece] of byStart.entries()) {
    // nothing crosses this gap from the top to the bottom of the page
    if (piece.x - reach > (right - left) * 0.02 && i > 0) {
      const sides = [byStart.slice(0, i), byStart.slice(i)];
      if (sides.every(isRunningText)) return sides.flatMap(columns);
    }
    reach = Math.max(reach, piece.end);
  }
  return [pieces];
}

/** Long lines are sentences; short ones are the cells of a table, which must stay in their rows. */
function isRunningText(pieces: Piece[]) {
  const lines = joined(rows(pieces)).split(/\n+/);
  const letters = lines.reduce((sum, line) => sum + line.length, 0);
  return lines.length > 2 && letters / lines.length > 25;
}

function rows(pieces: Piece[]): Piece[] {
  const lines: Piece[][] = [];
  for (const piece of [...pieces].sort((a, b) => a.y - b.y)) {
    const line = lines.at(-1);
    if (line && piece.y - line[0].y < piece.size * 0.5) line.push(piece);
    else lines.push([piece]);
  }
  return lines.flatMap((line) => line.sort((a, b) => a.x - b.x));
}

/** What someone typed into a form, and their notes, are not part of the page's own text. */
async function formFields(page: PDFPageProxy): Promise<string> {
  const lines: string[] = [];
  for (const note of await page.getAnnotations()) {
    const label = note.alternativeText || note.fieldName || "";
    if (note.checkBox || note.radioButton) {
      const on = note.checkBox
        ? note.fieldValue === note.exportValue
        : note.fieldValue && note.fieldValue === note.buttonValue;
      if (on) lines.push(`${label}: ${note.buttonValue ?? "yes"}`);
    } else if (note.subtype === "Widget") {
      const value = [note.fieldValue].flat().filter(Boolean).join(", ");
      if (value && note.fieldType !== "Sig") lines.push(`${label}: ${value}`);
    } else if (note.subtype === "FreeText" || note.subtype === "Text") {
      if (note.contentsObj?.str) lines.push(note.contentsObj.str);
    }
  }
  return lines.join("\n");
}

// Very common short words. Real text in these languages always has some of them.
const COMMON =
  /\b(the|and|of|to|in|is|for|with|on|a|de|la|el|le|les|et|en|und|der|die|das|ist|e|o|que|di|il|van|het|een|och|att|ki|ke|hai|ve|bir|yang|dan)\b/i;

/** Fonts without a proper letter table: the page looks fine, but its text comes out as nonsense. */
export function unreadable(text: string): boolean {
  const letters = text.replace(/\s/g, "");
  if (letters.length < 10) return false;
  const broken = letters.match(/[\uE000-\uF8FF\uFFFD\p{Cc}]/gu) ?? [];
  if (broken.length / letters.length > 0.1) return true;

  // Hindi and other Indian scripts: joined letters come out as odd Latin ones ("ग्राहक" as "Ťाहक")
  const odd = letters.match(/[\u0100-\u02FF]/g) ?? [];
  if (/[\u0900-\u0DFF]/.test(letters) && odd.length) return true;

  const words = text.match(/\b[a-z]{2,}\b/gi) ?? [];
  const latin = words.join("").length / letters.length > 0.6;
  return latin && words.length >= 25 && !COMMON.test(text);
}

// While an answer is still being written its Markdown is unfinished: "**bol" or "[a page](https://exa".
// This closes what is open, so half a sentence never shows its stars and brackets.

const FENCE = /^\s{0,3}```/;

export function tidy(text: string): string {
  const lines = text.split("\n");
  if (lines.filter((line) => FENCE.test(line)).length % 2) {
    // inside a block of code nothing else counts. The last line may be the start of the closing ```
    return `${text.replace(/\n`{1,2}$/, "")}\n\`\`\``;
  }
  const last = lines.length - 1;
  lines[last] = closeLine(lines[last]);
  return lines.join("\n");
}

function closeLine(line: string): string {
  if (FENCE.test(line)) return line;
  if (/^\s*(?:#{1,6}|[-*+]|\d+[.)]?)$/.test(line)) return ""; // only the sign of a heading or a list so far
  let text = line
    .replace(/!?\[([^\]]*)\]\([^)]*$/, "$1") // the address of a link is not complete
    .replace(/!?\[([^\]]*)$/, "$1");
  if (count(text, /`/g) % 2) return `${text}\``;
  text = text.replace(/(?<=^|[\s(])\*{1,2}$/, ""); // stars that nothing follows yet
  const words = text.replace(/^\s*[*]\s/, "").replace(/`[^`]*`/g, "");
  const bold = count(words, /\*\*/g) % 2 === 1;
  const italic = count(words.replaceAll("**", ""), /\*/g) % 2 === 1;
  // "**bold*" is one star short, not italic
  if (bold && italic && text.endsWith("*")) return `${text}*`;
  const end = text.trimEnd(); // "** " with a space before the closing stars would not count as bold
  return end + (italic ? "*" : "") + (bold ? "**" : "");
}

const count = (text: string, what: RegExp) => text.match(what)?.length ?? 0;

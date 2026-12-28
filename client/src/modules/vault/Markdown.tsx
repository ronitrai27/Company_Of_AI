// Shows a Vault file nicely. Only what these files use: headings, lists, bold and code. Never any HTML.
import type { ReactNode } from "react";

export function Markdown({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let list: { text: string; depth: number; numberMarker?: string }[] = [];
  let lines: string[] = [];

  const flush = () => {
    const key = blocks.length;
    if (lines.length)
      blocks.push(
        <p key={key} className="mt-2 leading-relaxed">
          {inline(lines.join(" "))}
        </p>,
      );
    if (list.length)
      blocks.push(
        <ul key={`${key}-list`} className="mt-2 space-y-1.5">
          {list.map((item, i) => (
            <li
              // biome-ignore lint/suspicious/noArrayIndexKey: the list is only ever replaced as a whole
              key={i}
              style={{ marginLeft: item.depth * 18 }}
              className="flex gap-2.5 leading-relaxed"
            >
              {item.numberMarker ? (
                <span className="shrink-0 tabular-nums">
                  {item.numberMarker}
                </span>
              ) : (
                <span className="mt-2.5 size-1 shrink-0 rounded-full bg-neutral-600" />
              )}
              <span className="min-w-0">{inline(item.text)}</span>
            </li>
          ))}
        </ul>,
      );
    lines = [];
    list = [];
  };

  for (const line of text.split(/\r?\n/)) {
    const heading = line.match(/^(#{1,6})\s+(.*)/);
    const item = line.match(/^(\s*)(?:[-*+]|(\d+[.)]))\s+(.*)/);
    if (heading) {
      flush();
      const big = heading[1].length === 1;
      const Tag = big ? "h3" : "h4";
      blocks.push(
        <Tag
          key={blocks.length}
          className={
            big
              ? "text-xl font-semibold tracking-tight text-neutral-900"
              : "mt-6 text-sm font-semibold text-neutral-900"
          }
        >
          {inline(heading[2])}
        </Tag>,
      );
    } else if (item) {
      if (lines.length) flush();
      const [, indent, numberMarker, text] = item;
      list.push({ text, depth: Math.floor(indent.length / 2), numberMarker });
    } else if (!line.trim()) flush();
    else if (list.length && /^\s/.test(line)) {
      const last = list[list.length - 1];
      last.text += ` ${line.trim()}`;
    } else {
      if (list.length) flush();
      lines.push(line.trim());
    }
  }
  flush();
  return <div className="text-sm wrap-anywhere text-neutral-700">{blocks}</div>;
}

const inline = (text: string) =>
  text.split(/(\*\*[^*]+\*\*|`[^`]+`)/).map((part, i) => {
    const key = `${i}-${part}`;
    if (/^\*\*.+\*\*$/.test(part))
      return (
        <strong key={key} className="font-semibold text-neutral-900">
          {part.slice(2, -2)}
        </strong>
      );
    if (/^`.+`$/.test(part))
      return (
        <code key={key} className="rounded bg-neutral-100 px-1 font-mono">
          {part.slice(1, -1)}
        </code>
      );
    return part;
  });

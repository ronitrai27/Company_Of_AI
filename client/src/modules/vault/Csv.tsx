// A .csv file as a table, such as a list of leads. Fields in quotes may hold commas, quotes and line breaks.

export function rows(text: string): string[][] {
  const all: string[][] = [];
  let row: string[] = [];
  let field = "";
  let quoted = false;
  const plain = text.replace(/^\uFEFF/, ""); // the mark that tells Excel it is UTF-8
  for (let i = 0; i < plain.length; i++) {
    const c = plain[i];
    if (quoted) {
      if (c !== '"') field += c;
      else if (plain[i + 1] === '"') field += plain[++i];
      else quoted = false;
    } else if (c === '"') quoted = true;
    else if (c === ",") {
      row.push(field);
      field = "";
    } else if (c === "\n") {
      all.push([...row, field]);
      row = [];
      field = "";
    } else if (c !== "\r") field += c;
  }
  if (field || row.length) all.push([...row, field]);
  return all;
}

export function Csv({ text }: { text: string }) {
  const [head = [], ...body] = rows(text);
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full border-collapse text-[13px]">
        <thead>
          <tr>
            {head.map((name, i) => (
              <th
                // biome-ignore lint/suspicious/noArrayIndexKey: the file does not change while it is shown
                key={i}
                className="border border-neutral-300 px-2 py-1.5 text-left font-semibold whitespace-nowrap"
              >
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {body.map((row, r) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: the file does not change while it is shown
            <tr key={r}>
              {row.map((cell, i) => (
                <td
                  // biome-ignore lint/suspicious/noArrayIndexKey: the file does not change while it is shown
                  key={i}
                  className="max-w-80 border border-neutral-300 px-2 py-1.5 align-top break-words"
                >
                  {cell.trim()}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

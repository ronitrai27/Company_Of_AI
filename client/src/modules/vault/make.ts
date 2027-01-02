// Server only. Makes the file you download from the text in the Vault: PDF, Word, plain text, or the Markdown itself.
// Plain code, no model: every word, number and link is the one that was saved.
import { join } from "node:path";
import {
  AlignmentType,
  Document,
  ExternalHyperlink,
  HeadingLevel,
  Packer,
  PageOrientation,
  Paragraph,
  Table,
  TableCell,
  TableRow,
  TextRun,
  WidthType,
} from "docx";
import type { PhrasingContent, RootContent } from "mdast";
import pdfMake from "pdfmake";
import type { Content, TDocumentDefinitions } from "pdfmake/interfaces";
import remarkGfm from "remark-gfm";
import remarkParse from "remark-parse";
import { unified } from "unified";
import type { VaultFile } from "./files";

/** Words that look the same: bold or not, with a link or without. */
type Piece = { text: string; bold?: boolean; link?: string };
/** All that a report is made of. */
type Block =
  | { is: "heading"; level: number; text: Piece[] }
  | { is: "text"; text: Piece[] }
  | { is: "item"; mark: string; depth: number; text: Piece[] }
  | { is: "table"; rows: Piece[][][] };

const WIDE = 5; // a table with more columns needs the page on its side

export async function make({
  name,
  content,
}: VaultFile): Promise<{ type: string; bytes: Uint8Array<ArrayBuffer> }> {
  if (name.endsWith(".pdf"))
    return { type: "application/pdf", bytes: await pdf(read(content)) };
  if (name.endsWith(".docx"))
    return {
      type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      bytes: await word(read(content)),
    };
  if (name.endsWith(".csv"))
    return {
      type: "text/csv; charset=utf-8",
      bytes: new TextEncoder().encode(content),
    };
  const plain = name.endsWith(".txt");
  return {
    type: `text/${plain ? "plain" : "markdown"}; charset=utf-8`,
    bytes: new TextEncoder().encode(plain ? txt(read(content)) : content),
  };
}

function read(markdown: string): Block[] {
  const tree = unified().use(remarkParse).use(remarkGfm).parse(markdown);
  return tree.children.flatMap((node) => blocks(node, 0));
}

function blocks(node: RootContent, depth: number): Block[] {
  switch (node.type) {
    case "heading":
      return [
        { is: "heading", level: node.depth, text: inline(node.children) },
      ];
    case "paragraph":
      return [{ is: "text", text: inline(node.children) }];
    case "list":
      return node.children.flatMap((item, i) => {
        const mark = node.ordered ? `${(node.start ?? 1) + i}.` : "•";
        return item.children.flatMap((child, n): Block[] =>
          child.type === "paragraph"
            ? [
                {
                  is: "item",
                  mark: n ? "" : mark,
                  depth,
                  text: inline(child.children),
                },
              ]
            : blocks(child, depth + 1),
        );
      });
    case "table":
      return [
        {
          is: "table",
          rows: node.children.map((row) =>
            row.children.map((cell) => inline(cell.children)),
          ),
        },
      ];
    case "blockquote":
      return node.children.flatMap((child) => blocks(child, depth));
    case "code":
    case "html":
      return [{ is: "text", text: [{ text: node.value }] }];
    default:
      return [];
  }
}

function inline(nodes: PhrasingContent[], look: Omit<Piece, "text"> = {}) {
  return nodes.flatMap((node): Piece[] => {
    if (node.type === "link") {
      const link = /^(https?|mailto):/.test(node.url) ? node.url : undefined;
      const inside = inline(node.children, { ...look, link });
      // the number of a source: on paper it needs its brackets
      return inside.map((p) =>
        /^\d+$/.test(p.text) ? { ...p, text: `[${p.text}]` } : p,
      );
    }
    if (node.type === "strong")
      return inline(node.children, { ...look, bold: true });
    if ("children" in node) return inline(node.children, look);
    if (node.type === "break") return [{ ...look, text: "\n" }];
    return "value" in node ? [{ ...look, text: node.value }] : [];
  });
}

// ---------------------------------------------------------------- text

function txt(all: Block[]) {
  const line = (text: Piece[]) =>
    text
      .map((p) =>
        p.link && !/^\[\d+\]$/.test(p.text) ? `${p.text} (${p.link})` : p.text,
      )
      .join("");
  return `${all
    .map((b) => {
      if (b.is === "heading") return `\n${line(b.text).toUpperCase()}\n`;
      if (b.is === "text") return `${line(b.text)}\n`;
      if (b.is === "item")
        return `${"  ".repeat(b.depth)}${b.mark || " "} ${line(b.text)}`;
      const [head, ...rows] = b.rows;
      // one block for each row, because columns of long sentences can't be read
      return rows
        .map((row) =>
          row.map((c, i) => `${line(head[i] ?? [])}: ${line(c)}`).join("\n"),
        )
        .join("\n\n")
        .concat("\n");
    })
    .join("\n")
    .trim()}\n`;
}

// ---------------------------------------------------------------- PDF

const font = (...path: string[]) =>
  join(process.cwd(), "node_modules", ...path);
const roboto = (weight: string) =>
  font("pdfmake", "build", "fonts", "Roboto", `Roboto-${weight}.ttf`);
const hindi = (weight: string) =>
  font(
    "@expo-google-fonts",
    "noto-sans-devanagari",
    weight,
    `NotoSansDevanagari_${weight}.ttf`,
  );
pdfMake.setFonts({
  Roboto: { normal: roboto("Regular"), bold: roboto("Medium") },
  Hindi: { normal: hindi("400Regular"), bold: hindi("700Bold") },
});
pdfMake.setUrlAccessPolicy(() => false); // a report never loads anything from the internet

const HINDI = /([\u0900-\u097f\u200c\u200d]+(?:\s+[\u0900-\u097f]+)*)/;
const toPdf = (text: Piece[]) =>
  text.flatMap(({ text, bold, link }) =>
    text
      .split(HINDI)
      .filter(Boolean)
      .map((part) => ({
        text: part,
        bold,
        ...(HINDI.test(part) && { font: "Hindi" }),
        ...(link && { link, color: "#2a50c8" }),
      })),
  );

async function pdf(all: Block[]) {
  const sizes = [20, 15, 13];
  const content = all.map((b): Content => {
    if (b.is === "heading")
      return {
        text: toPdf(b.text),
        fontSize: sizes[b.level - 1] ?? 11.5,
        bold: true,
        margin: [0, b.level === 1 ? 0 : 12, 0, 6],
        headlineLevel: 1,
      };
    if (b.is === "text") return { text: toPdf(b.text), margin: [0, 0, 0, 8] };
    if (b.is === "item")
      return {
        columns: [
          { width: 16, text: b.mark },
          { width: "*", text: toPdf(b.text) },
        ],
        margin: [b.depth * 14, 0, 0, 5],
      };
    const columns = Math.max(...b.rows.map((r) => r.length));
    return {
      table: {
        headerRows: 1,
        dontBreakRows: true,
        widths: Array(columns).fill("*"),
        body: b.rows.map((row, r) =>
          Array.from({ length: columns }, (_, i) => ({
            text: toPdf(row[i] ?? []),
            fontSize: 8.5,
            bold: r === 0,
            ...(r === 0 && { fillColor: "#f1f2f6" }),
          })),
        ),
      },
      layout: {
        hLineWidth: () => 0.5,
        vLineWidth: () => 0.5,
        hLineColor: () => "#c9ccd6",
        vLineColor: () => "#c9ccd6",
        paddingTop: () => 4,
        paddingBottom: () => 4,
      },
      margin: [0, 4, 0, 10],
    };
  });
  const document: TDocumentDefinitions = {
    content,
    pageSize: "A4",
    pageOrientation: isWide(all) ? "landscape" : "portrait",
    pageMargins: [48, 48, 48, 52],
    defaultStyle: { font: "Roboto", fontSize: 10.5, lineHeight: 1.25 },
    // a heading never stands alone at the bottom of a page
    pageBreakBefore: (node, nodes) =>
      node.headlineLevel === 1 &&
      node.startPosition.top > 60 &&
      nodes.getFollowingNodesOnPage().length === 0 &&
      nodes.getNodesOnNextPage().length > 0,
    footer: (page, pages) => ({
      text: `${page} / ${pages}`,
      alignment: "center",
      fontSize: 9,
      color: "#555555",
      margin: [0, 18, 0, 0],
    }),
  };
  return new Uint8Array(await pdfMake.createPdf(document).getBuffer());
}

const isWide = (all: Block[]) =>
  all.some((b) => b.is === "table" && b.rows[0].length > WIDE);

// ---------------------------------------------------------------- Word

async function word(all: Block[]) {
  const runs = (text: Piece[], size?: number, bold?: boolean) =>
    text.map((p) => {
      const look = { text: p.text, bold: p.bold || bold, size };
      if (!p.link) return new TextRun(look);
      const shown = new TextRun({ ...look, color: "2A50C8" });
      return new ExternalHyperlink({ link: p.link, children: [shown] });
    });
  const levels = [
    HeadingLevel.HEADING_1,
    HeadingLevel.HEADING_2,
    HeadingLevel.HEADING_3,
  ];
  const children = all.flatMap((b) => {
    if (b.is === "heading")
      return new Paragraph({
        heading: levels[b.level - 1] ?? HeadingLevel.HEADING_4,
        spacing: { before: 240, after: 100 },
        children: runs(b.text),
      });
    if (b.is === "text")
      return new Paragraph({ spacing: { after: 140 }, children: runs(b.text) });
    if (b.is === "item")
      return new Paragraph({
        indent: { left: 360 * (b.depth + 1), hanging: 360 },
        tabStops: [{ type: "left", position: 360 * (b.depth + 1) }],
        spacing: { after: 80 },
        children: [new TextRun(`${b.mark}\t`), ...runs(b.text)],
      });
    const rows = b.rows.map(
      (row, r) =>
        new TableRow({
          tableHeader: r === 0,
          cantSplit: true,
          children: row.map(
            (cell) =>
              new TableCell({
                margins: { top: 60, bottom: 60, left: 90, right: 90 },
                shading: r === 0 ? { fill: "F1F2F6" } : undefined,
                children: [
                  new Paragraph({
                    alignment: AlignmentType.LEFT,
                    children: runs(cell, 17, r === 0),
                  }),
                ],
              }),
          ),
        }),
    );
    return [
      new Table({ rows, width: { size: 100, type: WidthType.PERCENTAGE } }),
      new Paragraph({}),
    ];
  });
  const orientation = isWide(all)
    ? PageOrientation.LANDSCAPE
    : PageOrientation.PORTRAIT;
  const document = new Document({
    styles: { default: { document: { run: { font: "Calibri", size: 22 } } } },
    sections: [{ properties: { page: { size: { orientation } } }, children }],
  });
  return new Uint8Array(await Packer.toBuffer(document));
}

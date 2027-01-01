// Reads a Word file with Mammoth, which keeps headings, lists and tables. What Mammoth leaves out is added:
// headers, footers, diagrams, charts, and text inside pasted pictures.
import type JSZip from "jszip";
import { openOcr } from "./ocr";
import { ReadError, type Reading } from "./read";

const EXTRA =
  /^word\/(header\d*|footer\d*|footnotes|endnotes|diagrams\/data\d*|charts\/chart\d*)\.xml$/;
const SMALLEST = 120; // pixels: smaller pictures are icons
const PICTURE_MAX = 3000;

export async function readDocx(
  bytes: Uint8Array<ArrayBuffer>,
  { onProgress, signal }: Reading,
) {
  const { loadAsync } = (await import("jszip")).default;
  const zip = await loadAsync(bytes).catch(() => null);
  if (!zip) throw new ReadError("This Word file is damaged.");
  if (!zip.file("word/document.xml"))
    throw new ReadError("This isn't a Word document (.docx).");

  const pictures: Blob[] = [];
  const body = await mainText(bytes, pictures).catch(async (error) => {
    console.warn("Mammoth failed, reading the plain text", error);
    return plainText(zip, "word/document.xml");
  });
  signal.throwIfAborted();

  const parts = [body];
  for (const name of Object.keys(zip.files).filter((n) => EXTRA.test(n))) {
    const text = await plainText(zip, name);
    if (text && !parts.some((part) => part.includes(text))) parts.push(text);
  }
  parts.push(...(await pictureTexts(pictures, onProgress, signal)));
  return { text: parts.filter(Boolean).join("\n\n"), unread: [] };
}

async function mainText(bytes: Uint8Array<ArrayBuffer>, pictures: Blob[]) {
  const mammoth = (await import("mammoth")).default;
  const { value } = await mammoth.convertToHtml(
    { arrayBuffer: bytes.buffer },
    {
      convertImage: mammoth.images.imgElement(async (image) => {
        const data = await image.readAsArrayBuffer();
        pictures.push(new Blob([data], { type: image.contentType }));
        return { src: "" };
      }),
    },
  );
  // A document made this way is never shown, runs no scripts and loads nothing
  const page = new DOMParser().parseFromString(value, "text/html");
  return markdown(page.body);
}

/** The HTML Mammoth makes, as Markdown. */
function markdown(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return node.textContent ?? "";
  if (!(node instanceof Element)) return "";
  const inner = () => [...node.childNodes].map(markdown).join("");
  const tag = node.tagName;
  if (/^H[1-6]$/.test(tag))
    return `\n\n${"#".repeat(Number(tag[1]))} ${inner().trim()}\n\n`;
  if (tag === "BR") return "\n";
  if (tag === "P") return `${inner()}\n\n`;
  if (tag === "LI") return `- ${inner().trim()}\n`;
  if (tag === "UL" || tag === "OL") return `\n${inner()}\n`;
  if (tag === "TR") {
    const cells = [...node.children].map((cell) =>
      [...cell.childNodes].map(markdown).join("").trim().replace(/\s+/g, " "),
    );
    return `${cells.join(" | ")}\n`;
  }
  return inner();
}

/** All the text in one part of the file, without its layout. */
async function plainText(zip: JSZip, name: string) {
  const xml = (await zip.file(name)?.async("string")) ?? "";
  const part = new DOMParser().parseFromString(xml, "application/xml");
  const paragraphs = [...part.getElementsByTagName("*")].filter(
    (el) => el.localName === "p" || el.localName === "pt",
  );
  const texts = paragraphs.map((p) =>
    [...p.getElementsByTagName("*")]
      .filter((el) => el.localName === "t" || el.localName === "v")
      .map((el) => el.textContent)
      .join(""),
  );
  return [...new Set(texts.filter((text) => text.trim()))].join("\n");
}

async function pictureTexts(
  pictures: Blob[],
  onProgress: Reading["onProgress"],
  signal: AbortSignal,
) {
  if (!pictures.length) return [];
  const total = pictures.length;
  onProgress({ done: 0, total, scanning: true });
  const ocr = openOcr();
  try {
    const texts: string[] = [];
    for (const [i, picture] of pictures.entries()) {
      signal.throwIfAborted();
      const canvas = await toCanvas(picture);
      if (canvas) texts.push((await ocr.read(canvas, false)).text);
      onProgress({ done: i + 1 });
    }
    return texts;
  } finally {
    ocr.close();
  }
}

/** Null for icons, and for formats a browser cannot show (old Windows drawings). */
async function toCanvas(picture: Blob) {
  const image = await createImageBitmap(picture).catch(() => null);
  if (!image || image.width < SMALLEST || image.height < SMALLEST / 4)
    return null;
  // small screenshots are read better at twice their size
  const long = Math.max(image.width, image.height);
  const scale = Math.min(2, PICTURE_MAX / long);
  const canvas = document.createElement("canvas");
  canvas.width = image.width * scale;
  canvas.height = image.height * scale;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
  return canvas;
}

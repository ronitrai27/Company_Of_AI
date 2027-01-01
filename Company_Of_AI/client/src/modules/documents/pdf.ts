// Reads a PDF with PDF.js, the engine inside Firefox. Each page gives its own text; pages that are pictures,
// or whose fonts give nonsense, are drawn and read with text recognition (ocr.ts).
import type {
  PDFDocumentLoadingTask,
  PDFDocumentProxy,
  PDFPageProxy,
} from "pdfjs-dist";
import { MAX_CHARS } from "./limits";
import { newLines, OCR_LANES, type Ocr, openOcr } from "./ocr";
import { pageText, unreadable } from "./pdf-text";
import { ReadError, type Reading } from "./read";

const LONG_SIDE = 3000; // pixels: about 260 dots per inch on A4, sharp enough for small print
const FEW_LETTERS = 200; // a page with less text than this may have the rest in a picture or in shapes
const BIG_PICTURE = 150_000; // pixels: smaller ones are icons and logos

type PdfJs = typeof import("pdfjs-dist");

export async function readPdf(
  data: Uint8Array<ArrayBuffer>,
  { onProgress, onPassword, signal }: Reading,
) {
  // The "legacy" build is the same engine, made to run in older browsers too
  const pdfjs: PdfJs = await import("pdfjs-dist/legacy/build/pdf.mjs");
  const files = `${window.location.origin}/parsers`;
  pdfjs.GlobalWorkerOptions.workerSrc = `${files}/pdf.worker.min.mjs`;

  const options = {
    cMapUrl: `${files}/cmaps/`, // Chinese, Japanese and Korean text
    cMapPacked: true,
    standardFontDataUrl: `${files}/standard_fonts/`,
    wasmUrl: `${files}/wasm/`, // scans saved as JPEG 2000 or JBIG2
    iccUrl: `${files}/iccs/`,
    enableXfa: true, // Adobe LiveCycle forms
    verbosity: 0,
  };
  let task: PDFDocumentLoadingTask;
  const open = (bytes: Uint8Array<ArrayBuffer>) => {
    task = pdfjs.getDocument({ ...options, data: bytes.slice() }); // it empties what it is given
    task.onPassword = (unlock: (password: string) => void, reason: number) =>
      onPassword(reason === pdfjs.PasswordResponses.INCORRECT_PASSWORD).then(
        unlock,
        () => {}, // the user removed the file
      );
    return task.promise;
  };
  const stop = () => void task?.destroy();
  signal.addEventListener("abort", stop);

  const ocr = openOcr();
  try {
    const pdf = await open(data)
      .catch(() => {
        signal.throwIfAborted();
        return open(withNewEnd(data));
      })
      .catch((error) => {
        signal.throwIfAborted();
        console.warn("PDF did not open", error);
        throw new ReadError("This PDF is damaged and can't be opened.");
      });
    return await readPages(pdf, pdfjs, ocr, onProgress, signal);
  } finally {
    ocr.close();
    signal.removeEventListener("abort", stop);
    stop();
  }
}

/** A PDF that was cut off has lost its end, which says where to start reading. Writes a new one. */
function withNewEnd(data: Uint8Array<ArrayBuffer>) {
  const text = new TextDecoder("latin1").decode(data);
  const start = text.search(/\/Type\s*\/Catalog\b/);
  const object = [
    ...text.slice(0, Math.max(0, start)).matchAll(/(\d+)\s+(\d+)\s+obj\b/g),
  ].at(-1);
  if (!object) throw new ReadError("no start found");
  const end = `\ntrailer\n<< /Root ${object[1]} ${object[2]} R >>\n%%EOF\n`;
  const tail = new TextEncoder().encode(end);
  const whole = new Uint8Array(data.length + tail.length);
  whole.set(data);
  whole.set(tail, data.length);
  return whole;
}

async function readPages(
  pdf: PDFDocumentProxy,
  pdfjs: PdfJs,
  ocr: Ocr,
  onProgress: Reading["onProgress"],
  signal: AbortSignal,
) {
  const total = pdf.numPages;
  const texts: string[] = [];
  const unread: number[] = [];
  let next = 1;
  let done = 0;
  let letters = 0;
  onProgress({ done, total });

  cover(pdf).then(
    (cover) => onProgress({ cover }),
    () => {}, // only decoration
  );

  // A few pages at a time. Each lane takes the next page nobody has started.
  const lane = async () => {
    while (next <= total && letters < MAX_CHARS) {
      const number = next++;
      signal.throwIfAborted();
      try {
        const { text, missed } = await readPage(
          await pdf.getPage(number),
          pdf,
          pdfjs,
          ocr,
          () => onProgress({ scanning: true }),
        );
        texts[number] = text;
        letters += text.length;
        if (missed) unread.push(number);
      } catch (error) {
        signal.throwIfAborted();
        console.warn(`PDF page ${number} failed`, error);
        unread.push(number); // one broken page must not lose the others
      }
      onProgress({ done: ++done });
    }
  };
  await Promise.all(Array.from({ length: OCR_LANES }, lane));

  const text = texts
    .map((page, i) => (total > 1 && page ? `[Page ${i}]\n${page}` : page))
    .filter(Boolean)
    .join("\n\n");
  return { text, unread: unread.sort((a, b) => a - b) };
}

async function readPage(
  page: PDFPageProxy,
  pdf: PDFDocumentProxy,
  pdfjs: PdfJs,
  ocr: Ocr,
  onScan: () => void,
) {
  const own = await pageText(page, pdfjs);
  const letters = own.replace(/[^\p{L}\p{N}]/gu, "").length;
  const nonsense = unreadable(own);

  const drawn = await whatIsDrawn(page, pdfjs);
  const look =
    !pdf.isPureXfa &&
    (nonsense || drawn.bigPicture || (letters < FEW_LETTERS && drawn.anything));
  if (!look) {
    page.cleanup();
    return { text: own, missed: false };
  }

  onScan();
  const canvas = await draw(page, LONG_SIDE);
  page.cleanup();
  const alone = nonsense || letters < 20; // nothing else to go on for this page
  const seen = await ocr.read(canvas, alone);
  canvas.width = 0; // gives the memory back at once

  if (nonsense && seen.sure > 55) return { text: seen.text, missed: false };
  const extra = newLines(seen.text, own);
  const text = extra ? `${own}\n\n${extra}`.trim() : own;
  return { text, missed: alone && !text && drawn.bigPicture };
}

/** Pictures big enough to hold text, and whether there is anything on the page at all. */
async function whatIsDrawn(page: PDFPageProxy, { OPS }: PdfJs) {
  const { fnArray, argsArray } = await page.getOperatorList();
  const pictures = new Set<number>([
    OPS.paintImageXObject,
    OPS.paintInlineImageXObject,
    OPS.paintImageMaskXObject,
    OPS.paintImageXObjectRepeat,
    OPS.paintImageMaskXObjectGroup,
    OPS.paintInlineImageXObjectGroup,
  ]);
  let bigPicture = false;
  let pieces = 0;
  let anything = false;
  fnArray.forEach((fn, i) => {
    if (fn === OPS.constructPath || fn === OPS.shadingFill) anything = true;
    if (!pictures.has(fn)) return;
    anything = true;
    pieces++;
    const [first, w, h] = argsArray[i] ?? [];
    const width = typeof w === "number" ? w : first?.width;
    const height = typeof h === "number" ? h : first?.height;
    if (width * height >= BIG_PICTURE) bigPicture = true;
  });
  // some scanners cut one page into many small strips
  return { bigPicture: bigPicture || pieces > 20, anything };
}

async function draw(page: PDFPageProxy, longSide: number) {
  const size = page.getViewport({ scale: 1 });
  const viewport = page.getViewport({
    scale: longSide / Math.max(size.width, size.height),
  });
  const canvas = document.createElement("canvas");
  canvas.width = Math.ceil(viewport.width);
  canvas.height = Math.ceil(viewport.height);
  await page.render({
    canvas,
    viewport,
    background: "#ffffff",
    intent: "print", // "display" waits for the screen, so it stops in a background tab
  }).promise;
  return canvas;
}

async function cover(pdf: PDFDocumentProxy) {
  const canvas = await draw(await pdf.getPage(1), 240);
  return canvas.toDataURL("image/webp", 0.8);
}

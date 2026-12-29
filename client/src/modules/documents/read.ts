// Reads the text of a PDF, Word, PowerPoint, text or Markdown file inside the browser. The file itself is never uploaded.
import { readDocx } from "./docx";
import { MAX_CHARS, MAX_MB } from "./limits";
import { readPdf } from "./pdf";
import { readPptx } from "./pptx";

const NOT_OURS = "This isn't a PDF, DOCX, PPTX, TXT or MD file.";

export type Progress = {
  /** pages (or pictures) that are done, and how many there are */
  done: number;
  total: number;
  /** some pages are pictures, so their text is being recognised */
  scanning: boolean;
  /** a small picture of the first page */
  cover?: string;
};

export type Reading = {
  onProgress: (progress: Partial<Progress>) => void;
  /** the PDF is locked: ask for its password. `wrong` = the last one did not open it */
  onPassword: (wrong: boolean) => Promise<string>;
  signal: AbortSignal;
};

export type ReadResult = {
  text: string;
  /** it was longer than MAX_CHARS, so the end is missing */
  cut: boolean;
  /** pages where we found nothing to read although something is on them */
  unread: number[];
};

/** A problem the user can do something about. The message is shown as it is. */
export class ReadError extends Error {}

export async function readDocument(
  file: File,
  reading: Reading,
): Promise<ReadResult> {
  if (file.size === 0) throw new ReadError("This file is empty.");
  if (file.size > MAX_MB * 1024 * 1024)
    throw new ReadError(`This file is over ${MAX_MB} MB.`);

  const bytes = new Uint8Array(await file.arrayBuffer());
  const { text, unread } = await readBytes(bytes, reading);
  reading.signal.throwIfAborted();

  const clean = tidy(text);
  if (!/[\p{L}\p{N}]/u.test(clean))
    throw new ReadError("We couldn't find any text in this file.");
  return {
    text: clean.slice(0, MAX_CHARS),
    cut: clean.length > MAX_CHARS,
    unread,
  };
}

/** What a file really is decides how it is read, not its name. */
function readBytes(bytes: Uint8Array<ArrayBuffer>, reading: Reading) {
  const start = new TextDecoder("latin1").decode(bytes.subarray(0, 1024));
  if (start.includes("%PDF-")) return readPdf(bytes, reading);
  if (start.startsWith("PK")) return readOffice(bytes, reading);
  if (start.startsWith("\xD0\xCF\x11\xE0"))
    throw new ReadError(
      "This is an old or password-protected Word file. Save it as a normal .docx and add it again.",
    );
  if (/^(.PNG|\xFF\xD8\xFF|GIF8|RIFF)/.test(start))
    throw new ReadError(NOT_OURS);
  return { text: decodeText(bytes), unread: [] };
}

async function readOffice(bytes: Uint8Array<ArrayBuffer>, reading: Reading) {
  const { loadAsync } = (await import("jszip")).default;
  const zip = await loadAsync(bytes).catch(() => null);
  if (!zip) throw new ReadError("This Office file is damaged.");
  reading.signal.throwIfAborted();

  if (zip.file("word/document.xml")) return readDocx(zip, bytes, reading);
  if (zip.file("ppt/presentation.xml")) return readPptx(zip, reading);
  throw new ReadError(NOT_OURS);
}

/** Text files come in several encodings, and old Windows ones do not say which. */
function decodeText(bytes: Uint8Array): string {
  const [a, b] = bytes;
  if (a === 0xff && b === 0xfe)
    return new TextDecoder("utf-16le").decode(bytes);
  if (a === 0xfe && b === 0xff)
    return new TextDecoder("utf-16be").decode(bytes);

  const sample = bytes.subarray(0, 2000);
  const zeros = (odd: number) =>
    sample.filter((byte, i) => byte === 0 && i % 2 === odd).length;
  if (zeros(1) > sample.length / 5)
    return new TextDecoder("utf-16le").decode(bytes);
  if (zeros(0) > sample.length / 5)
    return new TextDecoder("utf-16be").decode(bytes);
  if (sample.includes(0)) throw new ReadError(NOT_OURS);

  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return new TextDecoder("windows-1252").decode(bytes);
  }
}

const tidy = (text: string) =>
  text
    .normalize("NFC")
    // joined letters some PDFs use: "ﬁ" is "fi"
    .replace(/[\uFB00-\uFB06]/g, (c) => c.normalize("NFKC"))
    // biome-ignore lint/suspicious/noControlCharactersInRegex: these are what we remove
    .replace(/[\u0000-\u0008\u000B-\u001F\u007F\u00AD\u200B\uFEFF]/g, (c) =>
      c === "\r" ? "\n" : "",
    )
    .replace(/[^\S\n]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();

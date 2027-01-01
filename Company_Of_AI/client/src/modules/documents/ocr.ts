// Reads text from a picture (a scanned page, a photo of a document, a screenshot) with Tesseract.
// It runs in this browser: the program and its language files come from our own server (copy-parsers.mjs).
import type { Worker } from "tesseract.js";

export type Seen = {
  text: string;
  /** 0 to 100: how sure it is about the text */
  sure: number;
};

type Way = { langs: "eng" | "eng+hin"; turn: 0 | 90 | 180 | 270 };

// Tried in this order until one gives a clear result. Most pages stop at the first.
const UPRIGHT: Way[] = [
  { langs: "eng", turn: 0 },
  { langs: "eng+hin", turn: 0 },
  { langs: "eng", turn: 180 },
];
const SIDEWAYS: Way[] = [
  { langs: "eng", turn: 90 },
  { langs: "eng", turn: 270 },
  { langs: "eng+hin", turn: 90 },
  { langs: "eng+hin", turn: 270 },
];
const CLEAR = 75;
const LINE_MIN = 45; // a line below this is noise from a photo or a logo

type Reader = { worker: Worker; langs: Way["langs"] };

/** One per page that is read at the same time. */
export const OCR_LANES = Math.max(
  1,
  Math.min(3, Math.floor((globalThis.navigator?.hardwareConcurrency ?? 2) / 2)),
);

// All documents share these readers, because each one holds a lot of memory
let all: Promise<Reader>[] = [];
let free: Reader[] = [];
let waiting: ((reader: Reader) => void)[] = [];
let documents = 0;

async function take(): Promise<Reader> {
  const reader = free.pop();
  if (reader) return reader;
  if (all.length < OCR_LANES) {
    const started = start();
    all.push(started);
    return started;
  }
  return new Promise((resolve) => waiting.push(resolve));
}

function giveBack(reader: Reader) {
  const next = waiting.shift();
  if (next) next(reader);
  else free.push(reader);
}

/** Text recognition for one document. Call close() when it is done: the last one out stops the readers. */
export function openOcr() {
  documents++;
  let lastGood = UPRIGHT[0]; // the pages of one scan are usually all turned the same way

  return {
    /** `hard` also tries other languages and turned pages: for pages that have no other text. */
    async read(picture: HTMLCanvasElement, hard: boolean): Promise<Seen> {
      evenLight(picture);
      const reader = await take();
      try {
        let ways = [lastGood];
        if (hard) {
          const all = isSideways(picture) ? SIDEWAYS : UPRIGHT;
          ways = all.includes(lastGood)
            ? [lastGood, ...all.filter((way) => way !== lastGood)]
            : all;
        }
        let best: Seen & { way: Way } = { text: "", sure: 0, way: ways[0] };
        for (const way of ways) {
          const seen = await look(reader, turned(picture, way.turn), way.langs);
          if (score(seen) > score(best)) best = { ...seen, way };
          if (seen.sure >= CLEAR) break;
        }
        if (best.sure >= CLEAR) lastGood = best.way;
        return best;
      } finally {
        giveBack(reader);
      }
    },
    close() {
      if (--documents > 0) return;
      const stopping = all;
      all = [];
      free = [];
      waiting = [];
      for (const started of stopping)
        started.then(
          ({ worker }) => worker.terminate(),
          () => {},
        );
    },
  };
}

export type Ocr = ReturnType<typeof openOcr>;

const score = ({ text, sure }: Seen) =>
  sure * Math.min(1, text.replace(/\s/g, "").length / 20);

async function start(): Promise<Reader> {
  const { createWorker, OEM } = await import("tesseract.js");
  const files = `${window.location.origin}/parsers/ocr`;
  const worker = await createWorker("eng", OEM.LSTM_ONLY, {
    workerPath: `${files}/worker.min.js`,
    workerBlobURL: false,
    corePath: files,
    langPath: files,
  });
  return { worker, langs: "eng" };
}

async function look(
  reader: Reader,
  picture: HTMLCanvasElement,
  langs: Way["langs"],
): Promise<Seen> {
  if (reader.langs !== langs) {
    await reader.worker.reinitialize(langs, 1);
    reader.langs = langs;
  }
  const { data } = await reader.worker.recognize(
    picture,
    { rotateAuto: true }, // straightens a page that was scanned a little crooked
    { text: true, blocks: true },
  );
  const paragraphs = (data.blocks ?? []).flatMap((block) => block.paragraphs);
  const kept = paragraphs.map(({ lines }) =>
    lines.filter((line) => line.confidence >= LINE_MIN),
  );
  const lines = kept.flat();
  const letters = lines.reduce((sum, line) => sum + line.text.length, 0);
  return {
    text: kept
      .filter((p) => p.length)
      .map((p) => p.map((line) => line.text.trim()).join("\n"))
      .join("\n\n"),
    sure: letters
      ? lines.reduce((sum, l) => sum + l.confidence * l.text.length, 0) /
        letters
      : 0,
  };
}

/** A phone photo is darker on one side. Makes the paper equally white everywhere; other pictures stay as they are. */
function evenLight(picture: HTMLCanvasElement) {
  const { width, height } = picture;
  const ctx = picture.getContext("2d", { willReadFrequently: true });
  if (!ctx) return;
  const image = ctx.getImageData(0, 0, width, height);
  const { data } = image;

  // How light the paper is in each part: the brightest tenth there, so the letters don't count
  const N = 24;
  const paper = new Float64Array(N * N);
  for (let row = 0; row < N; row++)
    for (let col = 0; col < N; col++) {
      const lights: number[] = [];
      for (let i = 0; i < 400; i++) {
        const x = Math.floor(((col + (i % 20) / 20) * width) / N);
        const y = Math.floor(((row + Math.floor(i / 20) / 20) * height) / N);
        lights.push(data[(y * width + x) * 4 + 1]);
      }
      paper[row * N + col] = lights.sort((a, b) => b - a)[40];
    }

  // A shadow changes slowly over the page. Sharp changes are part of the picture itself, so leave those.
  const sorted = [...paper].sort((a, b) => a - b);
  const dark = sorted[Math.floor(N * N * 0.05)];
  const light = sorted[Math.floor(N * N * 0.95)];
  let sharp = 0;
  for (let i = 1; i < N * N; i++) {
    if (i % N && Math.abs(paper[i] - paper[i - 1]) > 30) sharp++;
    if (i >= N && Math.abs(paper[i] - paper[i - N]) > 30) sharp++;
  }
  if (light - dark < 40 || dark < 30 || sharp > N) return;

  for (let y = 0; y < height; y++) {
    const v = Math.min(N - 1.001, Math.max(0, (y / height) * N - 0.5));
    const row = Math.floor(v);
    for (let x = 0; x < width; x++) {
      const u = Math.min(N - 1.001, Math.max(0, (x / width) * N - 0.5));
      const col = Math.floor(u);
      const at = row * N + col;
      const top = paper[at] + (paper[at + 1] - paper[at]) * (u - col);
      const low =
        paper[at + N] + (paper[at + N + 1] - paper[at + N]) * (u - col);
      const here = top + (low - top) * (v - row);
      const i = (y * width + x) * 4;
      const value = Math.min(255, (data[i + 1] / here) * 245);
      data[i] = data[i + 1] = data[i + 2] = value;
    }
  }
  ctx.putImageData(image, 0, 0);
}

/** Lines of text are dark and light stripes. If the stripes go up and down, the page lies on its side. */
function isSideways(picture: HTMLCanvasElement): boolean {
  const size = 400;
  const small = document.createElement("canvas");
  small.width = size;
  small.height = size;
  const ctx = small.getContext("2d", { willReadFrequently: true });
  if (!ctx) return false;
  ctx.drawImage(picture, 0, 0, size, size);
  const { data } = ctx.getImageData(0, 0, size, size);
  const across = new Float64Array(size);
  const down = new Float64Array(size);
  for (let y = 0; y < size; y++)
    for (let x = 0; x < size; x++) {
      const light = data[(y * size + x) * 4 + 1];
      across[y] += light;
      down[x] += light;
    }
  const stripes = (sums: Float64Array) =>
    sums.reduce((sum, v, i) => (i ? sum + (v - sums[i - 1]) ** 2 : 0), 0);
  return stripes(down) > stripes(across) * 1.5;
}

function turned(picture: HTMLCanvasElement, turn: Way["turn"]) {
  if (turn === 0) return picture;
  const canvas = document.createElement("canvas");
  const side = turn !== 180;
  canvas.width = side ? picture.height : picture.width;
  canvas.height = side ? picture.width : picture.height;
  const ctx = canvas.getContext("2d");
  if (!ctx) return picture;
  ctx.translate(canvas.width / 2, canvas.height / 2);
  ctx.rotate((turn * Math.PI) / 180);
  ctx.drawImage(picture, -picture.width / 2, -picture.height / 2);
  return canvas;
}

/** Lines the recognition found that are not in the text we already have. */
export function newLines(seen: string, known: string): string {
  const words = new Set(wordsOf(known));
  return seen
    .split("\n")
    .filter((line) => {
      const mine = wordsOf(line);
      const missing = mine.filter((word) => !words.has(word)).length;
      return mine.length > 0 && missing / mine.length > 0.4;
    })
    .join("\n");
}

const wordsOf = (text: string) =>
  text.toLowerCase().match(/[\p{L}\p{M}\p{N}]{2,}/gu) ?? [];

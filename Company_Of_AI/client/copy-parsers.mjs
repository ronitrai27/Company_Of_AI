// Copies the files the document readers load at run time (PDF worker, fonts, image decoders, text recognition)
// from node_modules to public/parsers, so they come from our own server and never from a CDN.
// Runs before `pnpm dev` and `pnpm build`.
import { cpSync, mkdirSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);
const folderOf = (name, from = require) =>
  dirname(from.resolve(`${name}/package.json`));

const to = join(import.meta.dirname, "public", "parsers");
const copy = (from, name) => cpSync(from, join(to, name), { recursive: true });

rmSync(to, { recursive: true, force: true });
mkdirSync(to, { recursive: true });

const pdf = folderOf("pdfjs-dist");
copy(join(pdf, "legacy/build/pdf.worker.min.mjs"), "pdf.worker.min.mjs");
for (const folder of ["cmaps", "standard_fonts", "wasm", "iccs"])
  copy(join(pdf, folder), folder);

const tesseract = folderOf("tesseract.js");
copy(join(tesseract, "dist/worker.min.js"), "ocr/worker.min.js");
const core = folderOf(
  "tesseract.js-core",
  createRequire(join(tesseract, "package.json")),
);
for (const kind of ["lstm", "simd-lstm", "relaxedsimd-lstm"])
  copy(
    join(core, `tesseract-core-${kind}.wasm.js`),
    `ocr/tesseract-core-${kind}.wasm.js`,
  );
for (const lang of ["eng", "hin"])
  copy(
    join(
      folderOf(`@tesseract.js-data/${lang}`),
      "4.0.0_best_int",
      `${lang}.traineddata.gz`,
    ),
    `ocr/${lang}.traineddata.gz`,
  );

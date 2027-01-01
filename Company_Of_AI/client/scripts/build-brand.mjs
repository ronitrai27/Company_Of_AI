// Builds every AIKYΛ brand file from the shapes below: SVG, PNG, favicon.ico, and the shapes the
// animated logo in src/modules/brand draws, so the still and moving versions never drift apart.
// Run from client/:  node scripts/build-brand.mjs
// Letters are outlines, so the logo looks the same on machines without our font.
import { mkdir, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const brandDir = path.join(root, "public", "brand");
const appDir = path.join(root, "src", "app");
const moduleDir = path.join(root, "src", "modules", "brand");

// sharp ships with next, so borrow it instead of adding a dependency
const require = createRequire(import.meta.url);
const sharp = createRequire(require.resolve("next/package.json"))("sharp");

const n = (v) => Number(v.toFixed(2));

// ---------------------------------------------------------------- mark (512 x 512)
const C = 256;
const PETAL_DIST = 150;
const PETAL_R = 86;
// clockwise from the top right; painted in this order, each fading into the next
const PETALS = [
  { deg: -60, color: "#2f7dff" },
  { deg: 0, color: "#7a3dff" },
  { deg: 60, color: "#ff1fc7" },
  { deg: 120, color: "#ff7426" },
  { deg: 180, color: "#f3a6b4" },
  { deg: 240, color: "#7fb0ff" },
];
const petals = PETALS.map(({ deg, color }) => {
  const a = (deg * Math.PI) / 180;
  return {
    color,
    x: n(C + PETAL_DIST * Math.cos(a)),
    y: n(C + PETAL_DIST * Math.sin(a)),
  };
});

/** Closed path through `pts` with every corner rounded by radius `r`. */
function rounded(pts, r) {
  let d = "";
  pts.forEach((p, i) => {
    const prev = pts[(i + pts.length - 1) % pts.length];
    const next = pts[(i + 1) % pts.length];
    const toward = (q) => {
      const len = Math.hypot(q[0] - p[0], q[1] - p[1]);
      const k = Math.min(r, len / 2) / len;
      return [n(p[0] + (q[0] - p[0]) * k), n(p[1] + (q[1] - p[1]) * k)];
    };
    d += `${i ? "L" : "M"}${toward(prev).join(" ")}Q${p.map(n).join(" ")} ${toward(next).join(" ")}`;
  });
  return `${d}Z`;
}

/** Λ: the last letter of the name, also the white peak inside the mark. */
const lambda = (x, y, w, h, stem) => {
  const mid = x + w / 2;
  const cap = stem * 0.56; // half width of the flat top
  const inner = h * (1 - (w / 2 - stem) / (w / 2 - cap + stem * 0.12));
  return [
    [x, y + h],
    [mid - cap, y],
    [mid + cap, y],
    [x + w, y + h],
    [x + w - stem * 1.1, y + h],
    [mid, y + inner],
    [x + stem * 1.1, y + h],
  ];
};

const PEAK = rounded(lambda(166, 162, 180, 166, 40), 9);
const CORE_R = 130;
const FADE_R = 215;
const FADE_FROM = 0.36;
const BASE = "#a866f0";

const markDefs = (id) => `<clipPath id="${id}-c">
${petals.map((p) => `<circle cx="${p.x}" cy="${p.y}" r="${PETAL_R}"/>`).join("")}<circle cx="${C}" cy="${C}" r="${CORE_R}"/>
</clipPath>
${petals
  .map(
    (p, i) =>
      `<radialGradient id="${id}-${i}" gradientUnits="userSpaceOnUse" cx="${p.x}" cy="${p.y}" r="${FADE_R}"><stop offset="${FADE_FROM}" stop-color="${p.color}"/><stop offset="1" stop-color="${p.color}" stop-opacity="0"/></radialGradient>`,
  )
  .join("\n")}`;

const markBody = (id) => `<g clip-path="url(#${id}-c)">
<path fill="${BASE}" d="M0 0h512v512H0z"/>
${petals.map((_, i) => `<path fill="url(#${id}-${i})" d="M0 0h512v512H0z"/>`).join("\n")}
</g>
<path fill="#fff" d="${PEAK}"/>`;

const markSvg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" aria-label="Aikya">
<defs>${markDefs("m")}</defs>
${markBody("m")}
</svg>
`;

// ---------------------------------------------------------------- wordmark (cap height 100)
const S = 17.5; // stem
const R = 2.6;
const rect = (x, y, w, h) => [
  [x, y],
  [x + w, y],
  [x + w, y + h],
  [x, y + h],
];
const letters = [
  {
    w: 98,
    shapes: (x) => [
      lambda(x, 0, 98, 100, S),
      [
        [x + 24, 61],
        [x + 74, 61],
        [x + 80, 76],
        [x + 18, 76],
      ],
    ],
  },
  { w: S, shapes: (x) => [rect(x, 0, S, 100)] },
  {
    w: 80,
    shapes: (x) => [
      rect(x, 0, S, 100),
      // arm, then leg
      [
        [x + 56, 0],
        [x + 78, 0],
        [x + 12, 71],
        [x + 12, 47],
      ],
      [
        [x + 27, 45],
        [x + 40, 32],
        [x + 82, 100],
        [x + 60, 100],
      ],
    ],
  },
  {
    w: 92,
    shapes: (x) => [
      rect(x + 46 - S / 2, 48, S, 52),
      [
        [x, 0],
        [x + 20.5, 0],
        [x + 46, 43],
        [x + 71.5, 0],
        [x + 92, 0],
        [x + 54.75, 61],
        [x + 37.25, 61],
      ],
    ],
  },
  { w: 98, shapes: (x) => [lambda(x, 0, 98, 100, S)] },
];
const GAPS = [15, 21, 6, 4]; // optical spacing: A-I, I-K, K-Y, Y-Λ

function wordPath() {
  let x = 0;
  let d = "";
  letters.forEach((l, i) => {
    d += l
      .shapes(x)
      .map((p) => rounded(p, R))
      .join("");
    x += l.w + (GAPS[i] ?? 0);
  });
  return { d, width: x };
}
const word = wordPath();

const LOGO_H = 160;
const WORD_X = 196;
const logoW = Math.ceil(WORD_X + word.width);
const logoSvg = (
  ink,
) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${logoW} ${LOGO_H}" role="img" aria-label="Aikya">
<defs>${markDefs("l")}</defs>
<g transform="scale(${LOGO_H / 512})">${markBody("l")}</g>
<path fill="${ink}" transform="translate(${WORD_X} 30)" d="${word.d}"/>
</svg>
`;
const wordmarkSvg = (ink) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${Math.ceil(word.width)} 100" role="img" aria-label="Aikya"><path fill="${ink}" d="${word.d}"/></svg>\n`;

// ---------------------------------------------------------------- raster + ico
const png = (svg, width) =>
  sharp(Buffer.from(svg), { density: 600 })
    .resize({ width })
    .png({ compressionLevel: 9 })
    .toBuffer();

/** An .ico is a small directory followed by ordinary PNGs. */
function ico(images) {
  const head = Buffer.alloc(6 + 16 * images.length);
  head.writeUInt16LE(1, 2);
  head.writeUInt16LE(images.length, 4);
  let offset = head.length;
  images.forEach(({ size, data }, i) => {
    const at = 6 + 16 * i;
    head.writeUInt8(size % 256, at); // 0 means 256
    head.writeUInt8(size % 256, at + 1);
    head.writeUInt16LE(1, at + 4);
    head.writeUInt16LE(32, at + 6);
    head.writeUInt32LE(data.length, at + 8);
    head.writeUInt32LE(offset, at + 12);
    offset += data.length;
  });
  return Buffer.concat([head, ...images.map((i) => i.data)]);
}

const WHITE = "#ffffff";
const INK = "#14121f";

const shapes = `// Generated by scripts/build-brand.mjs. Change the shapes there, not here.
export const PETALS = [
${petals.map((p) => `  { x: ${p.x}, y: ${p.y}, color: "${p.color}" },`).join("\n")}
];
export const PETAL_R = ${PETAL_R};
export const CORE_R = ${CORE_R};
export const FADE_R = ${FADE_R};
export const FADE_FROM = ${FADE_FROM};
export const BASE = "${BASE}";
export const PEAK =
  "${PEAK}";
export const WORD_WIDTH = ${Math.ceil(word.width)};
export const WORD =
  "${word.d}";
`;

await mkdir(brandDir, { recursive: true });
await mkdir(moduleDir, { recursive: true });
const out = (dir, name, data) => writeFile(path.join(dir, name), data);

await Promise.all([
  out(brandDir, "aikya-mark.svg", markSvg),
  out(brandDir, "aikya-logo-white.svg", logoSvg(WHITE)),
  out(brandDir, "aikya-logo-dark.svg", logoSvg(INK)),
  out(brandDir, "aikya-wordmark-white.svg", wordmarkSvg(WHITE)),
  out(brandDir, "aikya-wordmark-dark.svg", wordmarkSvg(INK)),
  out(brandDir, "aikya-mark.png", await png(markSvg, 1024)),
  out(brandDir, "aikya-logo-white.png", await png(logoSvg(WHITE), 2048)),
  out(brandDir, "aikya-logo-dark.png", await png(logoSvg(INK), 2048)),
  out(moduleDir, "shapes.ts", shapes),
  out(appDir, "icon.svg", markSvg),
  // iOS paints transparency black, so the home-screen icon gets its own background
  out(
    appDir,
    "apple-icon.png",
    await sharp({
      create: { width: 180, height: 180, channels: 4, background: WHITE },
    })
      .composite([{ input: await png(markSvg, 140) }])
      .png()
      .toBuffer(),
  ),
]);

const sizes = await Promise.all(
  [16, 32, 48, 256].map(async (size) => ({
    size,
    data: await png(markSvg, size),
  })),
);
const icon = ico(sizes);
await out(appDir, "favicon.ico", icon);
await out(brandDir, "aikya.ico", icon);
console.log(
  `brand files written to ${path.relative(root, brandDir)}, src/app and src/modules/brand`,
);

// Text and drawings on the boards are painted once onto a 2D canvas and used as a texture.
// Cheaper than 3D text, and it is painted again only when a card changes.
import { CanvasTexture, SRGBColorSpace } from "three";
import { inOrder, progressOf } from "@/modules/board/progress";
import type { Card } from "@/modules/board/types";

type Draw = (ctx: CanvasRenderingContext2D, w: number, h: number) => void;

export function canvasTexture(w: number, h: number, draw: Draw): CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (ctx) draw(ctx, w, h);
  const tex = new CanvasTexture(canvas);
  tex.colorSpace = SRGBColorSpace;
  tex.anisotropy = 4;
  return tex;
}

const HAND = "'Segoe Print', 'Bradley Hand', 'Comic Sans MS', cursive";
const SANS = "'Inter', 'Segoe UI', system-ui, sans-serif";

function roundRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
) {
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, r);
}

/** Cuts a line that is too long for its place, ending it with "...". */
function fit(ctx: CanvasRenderingContext2D, text: string, width: number) {
  if (ctx.measureText(text).width <= width) return text;
  let cut = text;
  while (cut && ctx.measureText(`${cut}...`).width > width)
    cut = cut.slice(0, -1);
  return `${cut.trimEnd()}...`;
}

const ROWS = 6;

/** Whiteboard: the name of every card and how far it is. All the rest is in the dialog behind it. */
export const drawBoard =
  (cards: Card[]): Draw =>
  (ctx, w, h) => {
    ctx.fillStyle = "#fbfbfa";
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = "#2f3a4a";
    ctx.strokeStyle = "#2f3a4a";
    ctx.lineWidth = 4;
    ctx.font = `700 50px ${HAND}`;
    ctx.fillText("Our tasks", 50, 82);
    ctx.beginPath();
    ctx.moveTo(50, 100);
    ctx.lineTo(50 + ctx.measureText("Our tasks").width, 95);
    ctx.stroke();

    const rows = inOrder(cards);
    const shown = rows.length > ROWS ? ROWS - 1 : rows.length;
    ctx.font = `600 35px ${HAND}`;
    rows.slice(0, shown).forEach((card, i) => {
      const y = 172 + i * 74;
      const part = progressOf(card);
      ctx.fillStyle = part === 1 ? "#6b7280" : "#2f3a4a";
      ctx.fillText(fit(ctx, card.title, 610), 50, y);
      roundRect(ctx, 700, y - 25, 230, 22, 11);
      ctx.fillStyle = "#e3e6ea";
      ctx.fill();
      if (part) {
        roundRect(ctx, 700, y - 25, Math.max(22, 230 * part), 22, 11);
        ctx.fillStyle = "#2e9d5b";
        ctx.fill();
      }
      ctx.fillStyle = part === 1 ? "#2e9d5b" : "#2f3a4a";
      ctx.fillText(`${Math.round(part * 100)}%`, 952, y);
    });
    ctx.fillStyle = "#2f3a4a";
    if (rows.length > shown)
      ctx.fillText(`+ ${rows.length - shown} more`, 50, 172 + shown * 74);
  };

// Which of the seven bars light up for each digit: top, upper right, lower right, bottom,
// lower left, upper left, middle.
const SEGMENTS = [
  "1111110",
  "0110000",
  "1101101",
  "1111001",
  "0110011",
  "1011011",
  "1011111",
  "1110000",
  "1111111",
  "1111011",
];

/** One LED digit. The unlit bars stay faintly visible, as on a real clock. */
function digit(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  value: number | null,
) {
  const [w, h, t] = [74, 144, 22];
  const half = h / 2;
  // centre line of each bar: from, to
  const bars: [number, number, number, number][] = [
    [0, 0, w, 0],
    [w, 0, w, half],
    [w, half, w, h],
    [0, h, w, h],
    [0, half, 0, h],
    [0, 0, 0, half],
    [0, half, w, half],
  ];
  bars.forEach(([x1, y1, x2, y2], i) => {
    const on = value !== null && SEGMENTS[value][i] === "1";
    ctx.fillStyle = on ? "#8dffd3" : "rgba(141,255,211,0.07)";
    ctx.shadowColor = on ? "rgba(70,255,180,0.8)" : "transparent";
    ctx.shadowBlur = on ? 18 : 0;
    // a bar with pointed ends, leaving a small gap to its neighbours
    const flat = y1 === y2;
    const length = (flat ? x2 - x1 : y2 - y1) - 8;
    ctx.save();
    ctx.translate(x + x1 + (flat ? 4 : 0), y + y1 + (flat ? 0 : 4));
    if (!flat) ctx.rotate(Math.PI / 2);
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(t / 2, -t / 2);
    ctx.lineTo(length - t / 2, -t / 2);
    ctx.lineTo(length, 0);
    ctx.lineTo(length - t / 2, t / 2);
    ctx.lineTo(t / 2, t / 2);
    ctx.fill();
    ctx.restore();
  });
  ctx.shadowColor = "transparent";
  ctx.shadowBlur = 0;
}

/** The face of the wall clock: black glass, LED time, the day and AM or PM. */
export const drawClockFace =
  (now: Date): Draw =>
  (ctx, w, h) => {
    ctx.clearRect(0, 0, w, h);
    const glass = ctx.createLinearGradient(0, 0, 0, h);
    glass.addColorStop(0, "#161a21");
    glass.addColorStop(1, "#05070a");
    ctx.fillStyle = glass;
    roundRect(ctx, 0, 0, w, h, 20);
    ctx.fill();

    const hour = now.getHours() % 12 || 12;
    const minute = now.getMinutes();
    ctx.save();
    ctx.transform(1, 0, -0.06, 1, 8, 0); // LED digits lean a little
    digit(ctx, 40, 48, hour > 9 ? 1 : null);
    digit(ctx, 144, 48, hour % 10);
    digit(ctx, 306, 48, Math.floor(minute / 10));
    digit(ctx, 410, 48, minute % 10);
    ctx.fillStyle = "#8dffd3";
    ctx.shadowColor = "rgba(70,255,180,0.8)";
    ctx.shadowBlur = 16;
    for (const y of [94, 146]) {
      ctx.beginPath();
      ctx.arc(262, y, 13, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();

    ctx.textAlign = "center";
    ctx.font = `800 76px ${SANS}`;
    ctx.fillStyle = "#ffb454";
    ctx.shadowColor = "rgba(255,160,60,0.7)";
    ctx.shadowBlur = 12;
    const day = now.toLocaleDateString("en-US", { weekday: "short" });
    ctx.fillText(day.toUpperCase(), 616, 108);
    ctx.font = `700 60px ${SANS}`;
    ctx.fillText(now.getHours() < 12 ? "AM" : "PM", 616, 192);
    ctx.shadowColor = "transparent";
    ctx.shadowBlur = 0;

    // light from the room caught on the glass
    const shine = ctx.createLinearGradient(0, 0, w * 0.5, h);
    shine.addColorStop(0, "rgba(255,255,255,0.14)");
    shine.addColorStop(0.45, "rgba(255,255,255,0.03)");
    shine.addColorStop(0.46, "rgba(255,255,255,0)");
    ctx.fillStyle = shine;
    roundRect(ctx, 0, 0, w, h, 20);
    ctx.fill();
  };

/** The soft shadow the clock throws on the wall. */
export const drawClockShadow: Draw = (ctx, w, h) => {
  ctx.shadowColor = "rgba(40,30,20,0.35)";
  ctx.shadowBlur = 24;
  ctx.shadowOffsetY = 1000; // only the shadow lands on the canvas, not the box that casts it
  ctx.fillRect(30, 25 - 1000, w - 60, h - 50);
};

/** Cork notice board with pinned notes. */
export const drawNoticeBoard: Draw = (ctx, w, h) => {
  ctx.fillStyle = "#c9a06c";
  ctx.fillRect(0, 0, w, h);
  // cork speckle
  for (let i = 0; i < 900; i++) {
    ctx.fillStyle = i % 2 ? "rgba(120,80,40,0.18)" : "rgba(255,235,200,0.18)";
    ctx.fillRect((i * 97) % w, (i * 53) % h, 3, 3);
  }
  ctx.fillStyle = "#d9463a";
  roundRect(ctx, 30, 24, 300, 62, 10);
  ctx.fill();
  ctx.fillStyle = "#fff";
  ctx.font = `800 36px ${SANS}`;
  ctx.fillText("IMPORTANT", 62, 68);

  const notes: [number, number, number, number, string, string[]][] = [
    [40, 120, 210, 150, "#ffffff", ["Approve before", "anything is sent"]],
    [280, 110, 200, 160, "#fff3b0", ["Monthly budget", "Rs 500"]],
    [60, 300, 190, 140, "#d7f0dd", ["Standup", "9:00 daily"]],
    [290, 300, 190, 140, "#e6e0ff", ["No secrets", "in prompts"]],
  ];
  notes.forEach(([x, y, nw, nh, color, lines], i) => {
    ctx.save();
    ctx.translate(x + nw / 2, y + nh / 2);
    ctx.rotate((i % 2 ? 1 : -1) * 0.04);
    ctx.shadowColor = "rgba(0,0,0,0.2)";
    ctx.shadowBlur = 6;
    ctx.shadowOffsetY = 3;
    ctx.fillStyle = color;
    ctx.fillRect(-nw / 2, -nh / 2, nw, nh);
    ctx.shadowColor = "transparent";
    ctx.fillStyle = "#333";
    ctx.font = `600 24px ${HAND}`;
    ctx.textAlign = "center";
    lines.forEach((l, j) => {
      ctx.fillText(l, 0, -6 + j * 32);
    });
    ctx.fillStyle = "#e0523f";
    ctx.beginPath();
    ctx.arc(0, -nh / 2 + 12, 9, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  });
};

/** Door sign. */
export const drawDoorSign: Draw = (ctx, w, h) => {
  ctx.fillStyle = "#2f3a4a";
  ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = "#ffffff";
  ctx.font = `600 52px ${SANS}`;
  ctx.textBaseline = "middle";
  ctx.fillText("Meeting room", 100, h / 2 + 2);
  // small padlock icon
  ctx.strokeStyle = "#ffd36b";
  ctx.fillStyle = "#ffd36b";
  ctx.lineWidth = 6;
  ctx.beginPath();
  ctx.arc(52, h / 2 - 8, 14, Math.PI, 0);
  ctx.stroke();
  ctx.fillRect(32, h / 2 - 8, 40, 32);
};

/** Monitor screen: a simple app UI. */
export const drawScreen: Draw = (ctx, w, h) => {
  const g = ctx.createLinearGradient(0, 0, w, h);
  g.addColorStop(0, "#1d2433");
  g.addColorStop(1, "#28324a");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);
  const colors = ["#7aa2ff", "#9ad1a8", "#ffd36b", "#c9a7ff", "#8fd3ff"];
  for (let i = 0; i < 9; i++) {
    ctx.fillStyle = colors[i % colors.length];
    ctx.globalAlpha = 0.85;
    roundRect(
      ctx,
      30 + (i % 3) * 18,
      30 + i * 30,
      120 + ((i * 53) % 180),
      12,
      6,
    );
    ctx.fill();
  }
  ctx.globalAlpha = 1;
  ctx.fillStyle = "#ffffff";
  ctx.globalAlpha = 0.12;
  roundRect(ctx, w - 170, 30, 140, h - 60, 12);
  ctx.fill();
  ctx.globalAlpha = 1;
};

/** Window view: soft sky. */
export const drawWindow: Draw = (ctx, w, h) => {
  const g = ctx.createLinearGradient(0, 0, 0, h);
  g.addColorStop(0, "#bfe0ff");
  g.addColorStop(1, "#eef7ff");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = "rgba(255,255,255,0.9)";
  for (const [x, y, r] of [
    [60, 70, 26],
    [90, 62, 32],
    [125, 72, 24],
    [190, 120, 20],
    [215, 112, 26],
  ]) {
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();
  }
};

/** Meeting room: the slide on the projector screen. */
export const drawSlide: Draw = (ctx, w, h) => {
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, w, h);
  // soft lavender shape on the right
  const g = ctx.createLinearGradient(w * 0.55, 0, w, h);
  g.addColorStop(0, "rgba(196,181,253,0.35)");
  g.addColorStop(1, "rgba(167,139,250,0.75)");
  ctx.fillStyle = g;
  ctx.beginPath();
  ctx.moveTo(w * 0.78, h * 0.1);
  ctx.bezierCurveTo(w * 1.02, h * 0.05, w * 1.0, h * 0.6, w * 0.95, h * 0.95);
  ctx.bezierCurveTo(w * 0.8, h * 1.05, w * 0.58, h * 0.95, w * 0.62, h * 0.7);
  ctx.bezierCurveTo(w * 0.66, h * 0.45, w * 0.6, h * 0.2, w * 0.78, h * 0.1);
  ctx.fill();
  ctx.fillStyle = "#18181b";
  ctx.font = `700 ${Math.round(h * 0.13)}px ${SANS}`;
  ctx.fillText("Team Sync", w * 0.08, h * 0.5);
  ctx.fillStyle = "#52525b";
  ctx.font = `500 ${Math.round(h * 0.055)}px ${SANS}`;
  ctx.fillText("Build. Ship. Grow.", w * 0.08, h * 0.62);
};

/** Meeting room: handwritten agenda on the frosted glass board (transparent background). */
export const drawAgenda: Draw = (ctx, w, h) => {
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = "#26303d";
  ctx.font = `600 ${Math.round(h * 0.11)}px ${HAND}`;
  ctx.fillText("Agenda:", w * 0.08, h * 0.2);
  ctx.strokeStyle = "#26303d";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(w * 0.08, h * 0.24);
  ctx.lineTo(w * 0.36, h * 0.24);
  ctx.stroke();
  ctx.font = `500 ${Math.round(h * 0.09)}px ${HAND}`;
  ["Product update", "Q4 goals", "Next steps"].forEach((t, i) => {
    ctx.fillText(`•  ${t}`, w * 0.12, h * (0.42 + i * 0.17));
  });
  ctx.beginPath();
  ctx.moveTo(w * 0.12, h * 0.86);
  ctx.lineTo(w * 0.5, h * 0.88);
  ctx.stroke();
};

// Text and drawings on the boards are painted once onto a 2D canvas and used as a texture.
// Cheaper than 3D text, and later the same function can paint real data (the agents' plan).
import { CanvasTexture, SRGBColorSpace } from "three";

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

function sticky(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  color: string,
  lines: string[],
  tilt: number,
) {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(tilt);
  ctx.shadowColor = "rgba(0,0,0,0.12)";
  ctx.shadowBlur = 8;
  ctx.shadowOffsetY = 4;
  ctx.fillStyle = color;
  ctx.fillRect(-70, -60, 140, 120);
  ctx.shadowColor = "transparent";
  ctx.fillStyle = "#3b3b3b";
  ctx.font = `600 22px ${HAND}`;
  ctx.textAlign = "center";
  lines.forEach((l, i) => {
    ctx.fillText(l, 0, -18 + i * 30);
  });
  ctx.restore();
}

/** Whiteboard: the week's plan as a little flow. */
export const drawPlanBoard: Draw = (ctx, w, h) => {
  ctx.fillStyle = "#fbfbfa";
  ctx.fillRect(0, 0, w, h);
  ctx.strokeStyle = "#2f3a4a";
  ctx.fillStyle = "#2f3a4a";
  ctx.lineWidth = 4;
  ctx.font = `700 46px ${HAND}`;
  ctx.fillText("Week 1 plan", 40, 70);
  ctx.beginPath();
  ctx.moveTo(40, 86);
  ctx.lineTo(330, 82);
  ctx.stroke();

  const boxes: [number, number, string][] = [
    [60, 150, "Research"],
    [330, 150, "Outreach"],
    [600, 150, "Launch"],
  ];
  ctx.font = `600 30px ${HAND}`;
  boxes.forEach(([x, y, label], i) => {
    roundRect(ctx, x, y, 200, 90, 14);
    ctx.stroke();
    ctx.fillText(label, x + 28, y + 56);
    if (i < boxes.length - 1) {
      ctx.beginPath();
      ctx.moveTo(x + 210, y + 45);
      ctx.lineTo(x + 262, y + 45);
      ctx.lineTo(x + 248, y + 33);
      ctx.moveTo(x + 262, y + 45);
      ctx.lineTo(x + 248, y + 57);
      ctx.stroke();
    }
  });

  // checklist
  ctx.font = `500 28px ${HAND}`;
  const items: [string, boolean][] = [
    ["20 dentist leads, Pune", true],
    ["Cold email draft", true],
    ["Landing page v1", false],
    ["Book 3 demo calls", false],
  ];
  items.forEach(([t, done], i) => {
    const y = 330 + i * 46;
    ctx.strokeRect(60, y - 24, 26, 26);
    if (done) {
      ctx.strokeStyle = "#2e9d5b";
      ctx.beginPath();
      ctx.moveTo(64, y - 10);
      ctx.lineTo(72, y - 2);
      ctx.lineTo(90, y - 26);
      ctx.stroke();
      ctx.strokeStyle = "#2f3a4a";
    }
    ctx.fillText(t, 104, y);
  });

  // red marker circle + deadline
  ctx.strokeStyle = "#e0523f";
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.ellipse(700, 390, 120, 46, -0.05, 0, Math.PI * 2);
  ctx.stroke();
  ctx.fillStyle = "#e0523f";
  ctx.font = `700 30px ${HAND}`;
  ctx.fillText("Due: Friday", 615, 400);

  sticky(ctx, 900, 120, "#ffe27a", ["Ask founder", "before send"], 0.06);
  sticky(ctx, 905, 300, "#ffc2d1", ["Budget", "check"], -0.05);
  sticky(ctx, 905, 470, "#bfe3ff", ["Standup", "9:00"], 0.04);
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

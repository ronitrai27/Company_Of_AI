// The shape of the hill in public/landing/meadow.webp and the camera that took the picture, so the agents
// stand exactly on the grass. Copied from infra/blender/build_landing_scene.py: change both together.
// x is right, y is up, z is towards us.

export const EYE = 2.1; // the camera's height, which is also the horizon
export const BACK = 10; // the camera's distance from the middle of the hill
export const HORIZON = 0.62; // how far down the picture the horizon is
export const FOV = (2 * Math.atan(((18 / 35) * 9) / 16) * 180) / Math.PI;

const smooth = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

/** Height of the grass. */
export function ground(x: number, z: number) {
  const far = -z;
  const crest = 2.55 * Math.exp(-(((x - 0.8) / 8.5) ** 2));
  const rise = smooth(-3, 9, far) * (1 - 1.3 * smooth(9, 20, far));
  return crest * rise + 0.1 * Math.sin(x * 0.55 + 1) * Math.cos(far * 0.4);
}

/** Where the 16:9 picture sits in a box of w by h pixels. `.land img` in hero.module.css does the same sum. */
export function frame(w: number, h: number) {
  const width = Math.max(w, h * 1.3);
  const height = (width * 9) / 16;
  return {
    width,
    height,
    left: (w - width) / 2,
    top: Math.max(HORIZON * (h - height), h - height),
  };
}

/** How far left and right of the middle we can see at depth z. */
export function halfView(w: number, h: number, z: number) {
  return ((BACK - z) * (18 / 35) * w) / frame(w, h).width;
}

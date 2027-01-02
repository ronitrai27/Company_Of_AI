/** What is behind the rooms. The pictures are in public/backgrounds (most come from scripts/build-backgrounds.py).
 *  "custom" is the user's own picture, see upload.ts.
 *  A design code (officeCode.ts) stores the position in this list: only add at the end, never move or remove. */
export const BACKGROUNDS = [
  { id: "sky", name: "Sky" },
  { id: "sunrise", name: "Sunrise" },
  { id: "lavender", name: "Lavender" },
  { id: "lake", name: "Lake" },
  { id: "dunes", name: "Dunes" },
  { id: "aurora", name: "Aurora" },
  { id: "hills", name: "Hills" },
  { id: "meadow", name: "Meadow" },
] as const;

export type BackgroundId = (typeof BACKGROUNDS)[number]["id"] | "custom";

export const DEFAULT_BACKGROUND = "sky";

export const isBackground = (id: unknown): id is BackgroundId =>
  id === "custom" || BACKGROUNDS.some((b) => b.id === id);

/** `uploaded` is the address of the user's own picture, if this browser has one. Without it: the default. */
export function backgroundImage(id: BackgroundId, uploaded?: string | null) {
  if (id === "custom" && uploaded) return `url("${uploaded}")`;
  return `url(/backgrounds/${id === "custom" ? DEFAULT_BACKGROUND : id}.webp)`;
}

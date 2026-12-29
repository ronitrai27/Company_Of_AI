/** What is behind the rooms. The pictures are in public/backgrounds (most come from scripts/build-backgrounds.py).
 *  "white" has no picture. "custom" is the user's own picture, see upload.ts. */
export const BACKGROUNDS = [
  { id: "white", name: "White" },
  { id: "sky", name: "Sky" },
  { id: "sunrise", name: "Sunrise" },
  { id: "lavender", name: "Lavender" },
  { id: "lake", name: "Lake" },
  { id: "dunes", name: "Dunes" },
  { id: "aurora", name: "Aurora" },
  { id: "hills", name: "Hills" },
  { id: "sea-glass", name: "Sea Glass" },
] as const;

export type BackgroundId = (typeof BACKGROUNDS)[number]["id"] | "custom";

export const isBackground = (id: unknown): id is BackgroundId =>
  id === "custom" || BACKGROUNDS.some((b) => b.id === id);

/** `uploaded` is the address of the user's own picture, if this browser has one. */
export function backgroundUrl(id: BackgroundId, uploaded?: string | null) {
  if (id === "white") return undefined;
  if (id === "custom") return uploaded || undefined;
  return `/backgrounds/${id}.webp`;
}

export function backgroundImage(id: BackgroundId, uploaded?: string | null) {
  const url = backgroundUrl(id, uploaded);
  return url ? `url("${url}")` : undefined;
}

/** What is behind the rooms. The pictures are in public/backgrounds (most come from scripts/build-backgrounds.py);
 *  all are light so the room stands out. The first one is plain white and has no picture. */
export const BACKGROUNDS = [
  { id: "white", name: "White" },
  { id: "sky", name: "Sky" },
  { id: "sunrise", name: "Sunrise" },
  { id: "lavender", name: "Lavender" },
  { id: "lake", name: "Lake" },
  { id: "dunes", name: "Dunes" },
  { id: "aurora", name: "Aurora" },
] as const;

export function backgroundUrl(i: number) {
  const background = BACKGROUNDS[i];
  return background && background.id !== "white"
    ? `/backgrounds/${background.id}.webp`
    : undefined;
}

export function backgroundImage(i: number) {
  const url = backgroundUrl(i);
  return url ? `url(${url})` : undefined;
}

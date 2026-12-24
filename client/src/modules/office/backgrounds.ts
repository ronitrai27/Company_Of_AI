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

export const backgroundImage = (i: number) =>
  i ? `url(/backgrounds/${BACKGROUNDS[i].id}.webp)` : undefined;

const KEY = "office-background";

/** Position in BACKGROUNDS of the one used last time on this computer. */
export function savedBackground() {
  const id = localStorage.getItem(KEY);
  return Math.max(
    0,
    BACKGROUNDS.findIndex((b) => b.id === id),
  );
}

export const saveBackground = (i: number) =>
  localStorage.setItem(KEY, BACKGROUNDS[i].id);

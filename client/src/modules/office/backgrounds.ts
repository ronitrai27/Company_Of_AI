/** What is behind the rooms. The pictures are in public/backgrounds; all are light so the room stands out. */
export const BACKGROUNDS = [
  { id: "white", name: "White" },
  { id: "sky", name: "Sky" },
  { id: "sunrise", name: "Sunrise" },
  { id: "hills", name: "Hills" },
] as const;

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

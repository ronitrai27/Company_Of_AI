// An office design as a short code to copy and paste, like AIKYA-0522-3003-9191-54.
// One sign for every place: the position of its item in the lists of decor.ts and backgrounds.ts. The first sign is a check, so a typing
// mistake is noticed. Newer versions may add signs at the end; an older one leaves those out.
import { BACKGROUNDS, type BackgroundId } from "./backgrounds";
import {
  coverOf,
  ITEMS,
  itemIn,
  type Placed,
  type PlaceId,
  SURFACES,
  slotOf,
} from "./decor";
import type { OfficeDesign } from "./officeDesign";

// no I, L, O and U: they look like other signs
const SIGNS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
const EMPTY = "Z"; // nothing there, or a background that can't be shared
const NAME = "AIKYA";

// The order in the code: only add at the end, never move or remove.
const ORDER: (PlaceId | "background")[] = [
  "background",
  "wall",
  "floor",
  "lounge",
  "shelf",
  "drink",
  "vault",
  "plant_corner",
  "plant_door",
  "plant_front",
  "plant_manager",
  "painting_manager",
  "painting_lounge",
];

function choices(place: PlaceId | "background"): readonly { id: string }[] {
  if (place === "background") return BACKGROUNDS;
  const surface = SURFACES.find((s) => s.id === place);
  return surface
    ? surface.items
    : ITEMS[slotOf(place as Exclude<PlaceId, "wall" | "floor">).kind];
}

/** 31 is a prime, so nearly every wrong sign and every two swapped ones give another check. */
function checkOf(signs: string) {
  let sum = 0;
  for (const sign of signs) sum = (sum * 3 + SIGNS.indexOf(sign)) % 31;
  return SIGNS[sum];
}

export function toCode(placed: Placed, background: BackgroundId): string {
  const signs = ORDER.map((place) => {
    const item =
      place === "background"
        ? background
        : place === "wall" || place === "floor"
          ? coverOf(place, placed)
          : itemIn(slotOf(place), placed);
    return SIGNS[choices(place).findIndex((c) => c.id === item)] ?? EMPTY;
  }).join("");
  const groups = (checkOf(signs) + signs).match(/.{1,4}/g) ?? [];
  return [NAME, ...groups].join("-");
}

/** null: this is not a code, or there is a typing mistake in it. */
export function fromCode(text: string) {
  const all = text.toUpperCase().replace(/[^A-Z0-9]/g, "");
  if (!all.startsWith(NAME)) return null;
  const code = all.slice(NAME.length).replace(/O/g, "0").replace(/[IL]/g, "1");
  const signs = code.slice(1);
  if (signs.length < ORDER.length || /U/.test(code)) return null;
  if (checkOf(signs) !== code[0]) return null;

  const design: OfficeDesign = { placed: {} };
  let skipped = signs.length - ORDER.length;
  ORDER.forEach((place, i) => {
    const item = choices(place)[SIGNS.indexOf(signs[i])]?.id;
    if (place === "background") {
      if (item) design.background = item as OfficeDesign["background"];
      else if (signs[i] !== EMPTY) skipped++;
    } else if (item) design.placed[place] = item;
    else if (signs[i] !== EMPTY) skipped++;
    else if (place !== "wall" && place !== "floor" && slotOf(place).removable)
      design.placed[place] = null;
  });
  return { design, skipped };
}

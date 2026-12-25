// The things in the office that the user can change, what they can become, and what stands there now.
// Models: public/models/decor/<slot>/<item>.glb, pictures: public/decor/<kind>_<item>.webp,
// both made by infra/blender/build_decor.py.
import { create } from "zustand";
import { persist } from "zustand/middleware";

type Kind = "plant" | "painting" | "vault" | "lounge";
type Point = [number, number, number];

export type DecorItem = { id: string; name: string };

export type SlotId =
  | "lounge"
  | "vault"
  | "plant_corner"
  | "plant_door"
  | "plant_front"
  | "plant_manager"
  | "painting_manager"
  | "painting_lounge";

/** A place in the office where one of several things can stand. */
export type Slot = {
  id: SlotId;
  kind: Kind;
  name: string;
  /** where it stands; must match SLOTS in build_decor.py */
  at: Point;
  /** where its name floats while it is being changed */
  label: Point;
  /** may be empty */
  removable?: boolean;
  /** hangs on the left wall, which we only see from the right */
  leftWall?: boolean;
  /** what is there before the user changes anything; null = empty */
  start: string | null;
};

export const ITEMS: Record<Kind, DecorItem[]> = {
  plant: [
    { id: "original", name: "Leafy fern" },
    { id: "snake", name: "Snake plant" },
    { id: "monstera", name: "Monstera" },
    { id: "olive", name: "Olive tree" },
    { id: "sculpture", name: "Linked rings" },
  ],
  painting: [
    { id: "original", name: "Triangle" },
    { id: "botanical", name: "Pressed leaves" },
    { id: "arches", name: "Arches" },
    { id: "dunes", name: "Evening dunes" },
    { id: "waves", name: "Three waves" },
  ],
  vault: [
    { id: "original", name: "File cabinet" },
    { id: "lockers", name: "Colour lockers" },
    { id: "oak", name: "Slatted oak" },
    { id: "safe", name: "Steel safe" },
  ],
  lounge: [
    { id: "original", name: "Round table" },
    { id: "pebble", name: "Pebble table" },
    { id: "curved", name: "Curved sofa" },
    { id: "corner", name: "Corner sofa" },
  ],
};

/** In the order in which the Next button walks through them. */
export const SLOTS: Slot[] = [
  {
    id: "lounge",
    kind: "lounge",
    name: "Lounge",
    at: [-2.55, 0, 1.9],
    label: [-2.55, 2.3, 1.9],
    start: "original",
  },
  {
    id: "painting_lounge",
    kind: "painting",
    name: "Lounge wall",
    at: [-5.02, 1.95, 3.85],
    label: [-5.02, 2.95, 3.85],
    removable: true,
    leftWall: true,
    start: null,
  },
  {
    id: "plant_corner",
    kind: "plant",
    name: "Corner plant",
    at: [-4.25, 0, -4.25],
    label: [-4.25, 2.25, -4.25],
    start: "original",
  },
  {
    id: "plant_door",
    kind: "plant",
    name: "Door plant",
    at: [2.05, 0, -4.3],
    label: [2.05, 1.75, -4.3],
    start: "original",
  },
  {
    id: "plant_front",
    kind: "plant",
    name: "Front plant",
    at: [4.4, 0, 4.4],
    label: [4.4, 1.9, 4.4],
    start: "original",
  },
  {
    id: "vault",
    kind: "vault",
    name: "Vault",
    at: [4.6, 0, -4.62],
    label: [4.6, 1.85, -4.62],
    start: "original",
  },
  {
    id: "plant_manager",
    kind: "plant",
    name: "Manager's plant",
    at: [5.7, 0, -4.7],
    label: [5.7, 1.8, -4.7],
    start: "original",
  },
  {
    id: "painting_manager",
    kind: "painting",
    name: "Manager's wall",
    at: [6.7, 1.9, -5.02],
    label: [6.7, 2.95, -5.02],
    removable: true,
    start: "original",
  },
];

export const slotOf = (id: SlotId) => SLOTS.find((s) => s.id === id) as Slot;

export const slotAfter = (id: SlotId) =>
  SLOTS[(SLOTS.findIndex((s) => s.id === id) + 1) % SLOTS.length];

export const modelOf = (slot: SlotId, item: string) =>
  `/models/decor/${slot}/${item}.glb`;

export const pictureOf = (kind: Kind, item: string) =>
  `/decor/${kind}_${item}.webp`;

type Placed = Partial<Record<SlotId, string | null>>;

/** What the user changed. It is kept on this computer, like the background. */
export const useDecor = create<{
  placed: Placed;
  place: (slot: SlotId, item: string | null) => void;
}>()(
  persist(
    (set) => ({
      placed: {},
      place: (slot, item) =>
        set((s) => ({ placed: { ...s.placed, [slot]: item } })),
    }),
    { name: "office-decor", partialize: ({ placed }) => ({ placed }) },
  ),
);

/** What stands in a slot now. Something we no longer have, or an empty place that must not be empty, gives the first item. */
export function itemIn(slot: Slot, placed: Placed): string | null {
  const id = placed[slot.id];
  if (id === null && slot.removable) return null;
  return ITEMS[slot.kind].some((i) => i.id === id)
    ? (id as string)
    : slot.start;
}

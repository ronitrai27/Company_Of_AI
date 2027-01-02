// The things in the office that the user can change, what they can become, and what stands there now.
// Models: public/models/decor/<slot>/<item>.glb, pictures: public/decor/<kind>_<item>.webp,
// both made by infra/blender/build_decor.py.
type Kind = "plant" | "painting" | "vault" | "lounge" | "shelf" | "drink";
type Point = [number, number, number];

export type DecorItem = { id: string; name: string };

export type SlotId =
  | "lounge"
  | "shelf"
  | "drink"
  | "vault"
  | "plant_corner"
  | "plant_door"
  | "plant_front"
  | "plant_manager"
  | "painting_manager"
  | "painting_lounge";

/** The walls and the floor: they are always there, only what covers them changes. */
export type SurfaceId = "wall" | "floor";

export type PlaceId = SlotId | SurfaceId;

/** What the user changed: place to item, null for an emptied place. */
export type Placed = Partial<Record<PlaceId, string | null>>;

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

// A design code (officeCode.ts) stores the position in these lists: only add at the end, never move or remove.
export const ITEMS: Record<Kind, DecorItem[]> = {
  plant: [
    { id: "original", name: "Leafy fern" },
    { id: "snake", name: "Snake plant" },
    { id: "monstera", name: "Monstera" },
    { id: "olive", name: "Olive tree" },
    { id: "sculpture", name: "Linked rings" },
    { id: "cactus", name: "Cactus" },
    { id: "bonsai", name: "Bonsai" },
    { id: "fig", name: "Fiddle-leaf fig" },
    { id: "stones", name: "Balanced stones" },
    { id: "moon", name: "Crescent moon" },
  ],
  painting: [
    { id: "original", name: "Triangle" },
    { id: "botanical", name: "Pressed leaves" },
    { id: "arches", name: "Arches" },
    { id: "dunes", name: "Evening dunes" },
    { id: "waves", name: "Three waves" },
    { id: "blue_hour", name: "Blue Hour" },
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
  shelf: [
    { id: "aquarium", name: "Aquarium" },
    { id: "trophies", name: "Trophy shelf" },
    { id: "original", name: "Bookshelf" },
  ],
  drink: [
    { id: "coffee", name: "Coffee machine" },
    { id: "original", name: "Water cooler" },
  ],
};

/** Made by infra/blender/surfaces.py. The first one is part of the room itself and has no model. */
export const SURFACES: { id: SurfaceId; name: string; items: DecorItem[] }[] = [
  {
    id: "wall",
    name: "Walls",
    items: [
      { id: "original", name: "Plaster" },
      { id: "brick", name: "Brick" },
      { id: "navy", name: "Navy panels" },
    ],
  },
  {
    id: "floor",
    name: "Floor",
    items: [
      { id: "original", name: "Grey tiles" },
      { id: "wood", name: "Real wood" },
      { id: "marble", name: "Marble" },
    ],
  },
];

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
    id: "shelf",
    kind: "shelf",
    name: "Shelf spot",
    at: [-4.55, 0, -1.6],
    label: [-4.55, 2.35, -1.6],
    start: "aquarium",
  },
  {
    id: "drink",
    kind: "drink",
    name: "Drinks corner",
    at: [4.5, 0, 0.6],
    label: [4.5, 2.15, 0.6],
    start: "coffee",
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

export const modelOf = (slot: PlaceId, item: string) =>
  `/models/decor/${slot}/${item}.glb`;

export const pictureOf = (kind: Kind | SurfaceId, item: string) =>
  `/decor/${kind}_${item}.webp`;

/** What stands in a slot now. Something we no longer have, or an empty place that must not be empty, gives the first item. */
export function itemIn(slot: Slot, placed: Placed): string | null {
  const id = placed[slot.id];
  if (id === null && slot.removable) return null;
  return ITEMS[slot.kind].some((i) => i.id === id)
    ? (id as string)
    : slot.start;
}

/** What covers the walls or the floor now. */
export function coverOf(id: SurfaceId, placed: Placed): string {
  const items = SURFACES.find((s) => s.id === id)?.items ?? [];
  return items.find((i) => i.id === placed[id])?.id ?? "original";
}

/** May this item be in this place? */
export function fits(place: string, item: unknown): boolean {
  const surface = SURFACES.find((s) => s.id === place);
  if (surface) return surface.items.some((i) => i.id === item);
  const slot = SLOTS.find((s) => s.id === place);
  if (!slot) return false;
  if (item === null) return Boolean(slot.removable);
  return ITEMS[slot.kind].some((i) => i.id === item);
}

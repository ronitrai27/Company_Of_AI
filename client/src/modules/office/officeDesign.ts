import { type BackgroundId, isBackground } from "./backgrounds";
import { ITEMS, SLOTS, type Slot, type SlotId } from "./decor";

type Placed = Partial<Record<SlotId, string | null>>;
type PortableBackground = Exclude<BackgroundId, "custom">;

export type OfficeDesign = {
  placed: Placed;
  background?: PortableBackground;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function isSlotItem(slot: Slot, item: unknown): boolean {
  if (item === null) return Boolean(slot.removable);
  return ITEMS[slot.kind].some((i) => i.id === item);
}

export function isPlaced(
  value: unknown,
): value is Record<string, string | null> {
  if (!isRecord(value)) return false;

  return Object.entries(value).every(([id, item]) => {
    const slot = SLOTS.find((s) => s.id === id);
    return Boolean(slot && isSlotItem(slot, item));
  });
}

function isPortableBackground(value: unknown): value is PortableBackground {
  return isBackground(value) && value !== "custom";
}

function cleanPlaced(value: Record<string, unknown>) {
  const placed: Placed = {};
  let skipped = 0;

  for (const [id, item] of Object.entries(value)) {
    if (item !== null && typeof item !== "string") {
      throw new Error("Invalid decoration value.");
    }

    const slot = SLOTS.find((s) => s.id === id);

    if (!slot || !isSlotItem(slot, item)) {
      skipped++;
      continue;
    }

    placed[slot.id] = item;
  }

  return { placed, skipped };
}

export function serializeOfficeDesign(
  placed: Placed,
  background: BackgroundId,
): string {
  const design: OfficeDesign = {
    placed: cleanPlaced(placed).placed,
  };

  if (isPortableBackground(background)) {
    design.background = background;
  }

  return JSON.stringify(design, null, 2);
}

export function parseOfficeDesign(text: string) {
  const value: unknown = JSON.parse(text);

  if (
    !isRecord(value) ||
    !isRecord(value.placed) ||
    Object.keys(value).some((key) => key !== "placed" && key !== "background")
  ) {
    throw new Error("Invalid office design file.");
  }

  const background = value.background;

  if (background !== undefined && !isPortableBackground(background)) {
    throw new Error("Invalid office background.");
  }

  const { placed, skipped } = cleanPlaced(value.placed);
  const design: OfficeDesign = { placed };

  if (background !== undefined) {
    design.background = background;
  }

  return { design, skipped };
}

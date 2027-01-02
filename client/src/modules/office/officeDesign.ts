// An office design as a file: what stands where, the walls, the floor and the background. Nothing else is in it.
// The file can come from anybody, so everything is checked. What this version does not know is left out.
import { type BackgroundId, isBackground } from "./backgrounds";
import { fits, type Placed, type PlaceId } from "./decor";

export type OfficeDesign = {
  placed: Placed;
  /** never "custom": the user's own picture stays in their browser */
  background?: Exclude<BackgroundId, "custom">;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

/** Only known places, each with something that can be there. The server checks with this too. */
export function isPlaced(value: unknown): value is Placed {
  return (
    isRecord(value) &&
    Object.entries(value).every(([id, item]) => fits(id, item))
  );
}

export function isPortable(
  background: unknown,
): background is OfficeDesign["background"] & string {
  return isBackground(background) && background !== "custom";
}

export function serializeOfficeDesign(
  placed: Placed,
  background: BackgroundId,
): string {
  const design: OfficeDesign = { placed };
  if (isPortable(background)) design.background = background;
  return JSON.stringify(design, null, 2);
}

/** Throws when it is not a design at all. `skipped`: how many things this version does not know. */
export function parseOfficeDesign(text: string) {
  const value: unknown = JSON.parse(text);
  if (!isRecord(value) || !isRecord(value.placed))
    throw new Error("Invalid office design file.");

  const design: OfficeDesign = { placed: {} };
  let skipped = 0;
  for (const [id, item] of Object.entries(value.placed)) {
    if (fits(id, item)) design.placed[id as PlaceId] = item as string | null;
    else skipped++;
  }
  if (isPortable(value.background)) design.background = value.background;
  else if (value.background !== undefined) skipped++;
  return { design, skipped };
}

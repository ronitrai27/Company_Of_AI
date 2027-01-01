// Pointing at something you can click inside one baked model: it lights up and the cursor becomes a hand.
// Three.js events treat the whole model as one thing, so coming from the wall onto the whiteboard is no "over" event.
// That is why every move looks again what is under the pointer.
import type { ThreeEvent } from "@react-three/fiber";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

export function useHover(idOf: (name: string) => string | undefined) {
  const [hot, setHot] = useState<string | null>(null);
  const now = useRef<string | null>(null);
  const point = useCallback((id: string | null) => {
    if (id === now.current) return; // the cursor may belong to an agent by now
    now.current = id;
    setHot(id);
    document.body.style.cursor = id ? "pointer" : "";
  }, []);
  useEffect(() => () => point(null), [point]);

  const events = useMemo(() => {
    const look = (e: ThreeEvent<PointerEvent>) => {
      const id = idOf(e.object.name) ?? null;
      if (id) e.stopPropagation();
      point(id);
    };
    return {
      onPointerOver: look,
      onPointerMove: look,
      onPointerOut: () => point(null),
    };
  }, [idOf, point]);
  /** `leave`: a dialog opens over it, so the hand has to go. */
  return { hot, events, leave: useCallback(() => point(null), [point]) };
}

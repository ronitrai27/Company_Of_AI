"use client";

// The Start / Stop meeting button that floats over the team table.
import { useEffect, useMemo } from "react";
import { usePinned } from "./Label";

export function MeetingButton({
  text,
  onClick,
}: {
  text: string;
  onClick: () => void;
}) {
  const el = useMemo(() => {
    const button = document.createElement("button");
    button.type = "button";
    button.className =
      "absolute left-0 top-0 z-10 cursor-pointer whitespace-nowrap rounded-full border border-neutral-300 bg-white/45 px-4 py-2 text-sm font-semibold text-neutral-900 outline-none transition-colors hover:bg-white/80 focus-visible:ring-2 focus-visible:ring-neutral-900";
    return button;
  }, []);
  const anchor = usePinned(el);

  useEffect(() => {
    el.textContent = text;
    el.onclick = onClick;
  }, [el, text, onClick]);

  return <group ref={anchor} position={[0, 0.8, 0.75]} />;
}

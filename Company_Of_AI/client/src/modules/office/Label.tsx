"use client";

// A tiny HTML label pinned to a 3D point. One plain <div>, positioned in the render loop.
// Replaces drei <Html>, which creates a React root per label and logs unmount warnings under React 19 dev.
import { useFrame, useThree } from "@react-three/fiber";
import { type RefObject, useEffect, useMemo, useRef } from "react";
import { type Group, type Object3D, Vector3 } from "three";

/** Keeps an HTML element on a 3D point: put the returned ref on a <group> at that point. */
export function usePinned(
  el: HTMLElement,
  follow?: RefObject<Object3D | null>,
) {
  const anchor = useRef<Group>(null);
  const gl = useThree((s) => s.gl);
  const invalidate = useThree((s) => s.invalidate);
  const v = useMemo(() => new Vector3(), []);

  useEffect(() => {
    el.style.display = "none"; // until the first frame knows where it goes
    gl.domElement.parentElement?.appendChild(el);
    invalidate();
    return () => el.remove();
  }, [gl, el, invalidate]);

  // runs only when a frame is drawn (demand mode), so it costs nothing while still
  useFrame(({ camera, size }) => {
    if (!anchor.current) return;
    el.style.display = follow?.current && !follow.current.visible ? "none" : "";
    anchor.current.getWorldPosition(v).project(camera);
    const x = (v.x * 0.5 + 0.5) * size.width;
    const y = (-v.y * 0.5 + 0.5) * size.height;
    el.style.transform = `translate(-50%, -50%) translate(${x}px, ${y}px)`;
  });
  return anchor;
}

export function Label({
  at,
  text,
  dot,
  hot,
  follow,
}: {
  at: [number, number, number];
  text: string;
  dot: string;
  hot: boolean;
  /** hide the label whenever this object is hidden (e.g. a board on a cut-away wall) */
  follow?: RefObject<Object3D | null>;
}) {
  const el = useMemo(() => {
    const d = document.createElement("div");
    // almost no background, so the office shows through; the white glow keeps the small text readable
    d.className =
      "pointer-events-none absolute left-0 top-0 z-10 flex items-center gap-1.5 whitespace-nowrap rounded-full bg-white/10 px-2 py-0.5 text-[10px] font-semibold text-zinc-900 [text-shadow:0_0_3px_#fff,0_0_3px_#fff,0_0_6px_#fff] transition-[scale] will-change-transform";
    const dotEl = document.createElement("span");
    dotEl.className = "size-1.5 rounded-full";
    dotEl.style.background = dot;
    d.append(dotEl, document.createTextNode(text));
    return d;
  }, [text, dot]);

  const anchor = usePinned(el, follow);

  useEffect(() => {
    el.style.scale = hot ? "1.1" : "1";
  }, [hot, el]);

  return <group ref={anchor} position={at} />;
}

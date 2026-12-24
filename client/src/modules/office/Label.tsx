"use client";

// A tiny HTML label pinned to a 3D point. One plain <div>, positioned in the render loop.
// Replaces drei <Html>, which creates a React root per label and logs unmount warnings under React 19 dev.
import { useFrame, useThree } from "@react-three/fiber";
import { type RefObject, useEffect, useMemo, useRef } from "react";
import { type Group, type Object3D, Vector3 } from "three";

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
  const anchor = useRef<Group>(null);
  const gl = useThree((s) => s.gl);
  const v = useMemo(() => new Vector3(), []);

  const el = useMemo(() => {
    const d = document.createElement("div");
    d.className =
      "pointer-events-none absolute left-0 top-0 z-10 flex items-center gap-2 whitespace-nowrap rounded-full bg-white/95 px-3 py-1 text-[13px] font-medium text-zinc-800 shadow-[0_4px_14px_rgba(0,0,0,0.10)] transition-[scale] will-change-transform";
    const dotEl = document.createElement("span");
    dotEl.className = "h-2 w-2 rounded-full";
    dotEl.style.background = dot;
    d.style.display = "none"; // until the first frame knows where it goes
    d.append(dotEl, document.createTextNode(text));
    return d;
  }, [text, dot]);

  useEffect(() => {
    const parent = gl.domElement.parentElement;
    parent?.appendChild(el);
    return () => el.remove();
  }, [gl, el]);

  useEffect(() => {
    el.style.scale = hot ? "1.1" : "1";
  }, [hot, el]);

  // runs only when a frame is drawn (demand mode), so labels cost nothing while still
  useFrame(({ camera, size }) => {
    if (!anchor.current) return;
    el.style.display = follow?.current && !follow.current.visible ? "none" : "";
    anchor.current.getWorldPosition(v).project(camera);
    const x = (v.x * 0.5 + 0.5) * size.width;
    const y = (-v.y * 0.5 + 0.5) * size.height;
    el.style.transform = `translate(-50%, -50%) translate(${x}px, ${y}px)`;
  });

  return <group ref={anchor} position={at} />;
}

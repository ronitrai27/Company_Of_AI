"use client";

// Moves the camera smoothly to the view it should have (view.ts), zooms a little, and lets the hand tool drag the room.
// Frames are drawn only while something moves.
import { OrbitControls } from "@react-three/drei";
import { useFrame, useStore, useThree } from "@react-three/fiber";
import { type ComponentRef, useEffect, useRef } from "react";
import {
  BAR,
  moveAside,
  placeCamera,
  type RoomId,
  type View,
  viewOf,
} from "./view";

type Controls = ComponentRef<typeof OrbitControls>;

const MIN_ZOOM = 0.8; // 1 = the size view.ts picked
const MAX_ZOOM = 1.9;
const SPEED = 6;

export type ZoomTo = { n: number; to: "in" | "out" };

/** How far to move this frame, 0 to 1. `dt` includes the pause before a move, so the first frame ignores it. */
function step(dt: number, first: boolean) {
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return calm ? 1 : 1 - Math.exp(-SPEED * (first ? 1 / 60 : dt));
}

export function Camera({
  room,
  angle,
  full,
  zoomTo,
  hand,
  show,
  onSide,
}: {
  room: RoomId;
  angle: number;
  full: boolean;
  zoomTo: ZoomTo;
  /** dragging moves the room */
  hand: boolean;
  /** a point that must not be under the dialog; the room moves a little to the left for it */
  show?: [number, number, number];
  /** which side wall is behind the room (only the old ?blockout room needs telling) */
  onSide: (s: "left" | "right") => void;
}) {
  const store = useStore();
  const { camera, invalidate } = useThree();
  const controls = useThree((s) => s.controls) as Controls | null;

  const now = useRef<View | null>(null);
  const goal = useRef<View | null>(null);
  const zoomGoal = useRef<number | null>(null); // where a button press is taking us
  const pan = useRef({ x: 0, y: 0 }); // how far the hand has moved the camera, in metres
  const aside = useRef({ now: 0, goal: 0 }); // pixels to the left, to keep `show` in sight
  const recentre = useRef(false); // taking `pan` back to 0
  const moving = useRef(false);
  const lastRoom = useRef<RoomId | null>(null);

  // `zoom`: how much closer than the view's own size
  function apply(view: View, zoom: number) {
    const { width, height } = store.getState().size;
    const { position, target } = placeCamera({
      ...view,
      x: view.x + pan.current.x,
      y: view.y + pan.current.y,
    });
    now.current = view;
    camera.position.copy(position);
    camera.lookAt(target);
    camera.zoom = view.fit * zoom;
    // the bar floats over the bottom: centre the room in the space above it
    const lift = BAR / 2;
    camera.setViewOffset(width, height, aside.current.now, lift, width, height);
    camera.updateProjectionMatrix();
    if (controls) {
      controls.target.copy(target);
      controls.minZoom = view.fit * MIN_ZOOM;
      controls.maxZoom = view.fit * MAX_ZOOM;
      controls.update();
    }
  }

  // biome-ignore lint/correctness/useExhaustiveDependencies: `apply` only reads refs and these values
  useEffect(() => {
    // A new room appears in place. A new angle or full view is a move the user can follow.
    goal.current = viewOf(room, angle, full, store.getState().size);
    if (lastRoom.current !== room || !now.current) {
      pan.current = { x: 0, y: 0 };
      apply(goal.current, 1);
    }
    recentre.current = true;
    lastRoom.current = room;
    zoomGoal.current = 1;
    onSide(angle === 0 ? "left" : "right");
    invalidate();

    return store.subscribe((state, before) => {
      if (state.size === before.size || !now.current) return;
      const midMove = now.current.az !== goal.current?.az;
      const zoom = camera.zoom / now.current.fit;
      goal.current = viewOf(room, angle, full, state.size);
      apply(midMove ? now.current : goal.current, zoom);
      // Resizing blanks the canvas. Draw at once, or the room flickers while the sidebar moves.
      state.advance(performance.now(), true);
      invalidate(); // `advance` uses up the queued frame, which would stop a move halfway
    });
  }, [room, angle, full, store, camera, controls, invalidate, onSide]);

  // After the effect above: it uses the view we are going to.
  // biome-ignore lint/correctness/useExhaustiveDependencies: a new room, angle or full view gives a new goal
  useEffect(() => {
    if (!goal.current) return;
    const { x, y, fit } = goal.current;
    const zoom = zoomGoal.current ?? camera.zoom / (now.current?.fit ?? fit);
    const moved = recentre.current ? { x: 0, y: 0 } : pan.current;
    aside.current.goal = show
      ? moveAside(
          show,
          { ...goal.current, x: x + moved.x, y: y + moved.y, fit: fit * zoom },
          store.getState().size,
        )
      : 0;
    invalidate();
  }, [show, room, angle, full, store, camera, invalidate]);

  // The hand tool. The middle of the room stays inside the window, so it cannot get lost.
  // biome-ignore lint/correctness/useExhaustiveDependencies: `apply` only reads refs and these values
  useEffect(() => {
    const canvas = store.getState().gl.domElement;
    if (!hand) return;
    canvas.style.cursor = "grab";
    let last: { x: number; y: number } | null = null;

    const down = (e: PointerEvent) => {
      if (e.button !== 0) return;
      last = { x: e.clientX, y: e.clientY };
      recentre.current = false;
      canvas.style.cursor = "grabbing";
    };
    const move = (e: PointerEvent) => {
      if (!last || !now.current) return;
      const { size } = store.getState();
      const keep = (v: number, pixels: number) => {
        const most = pixels / 2 / camera.zoom;
        return Math.min(most, Math.max(-most, v));
      };
      pan.current = {
        x: keep(pan.current.x - (e.clientX - last.x) / camera.zoom, size.width),
        y: keep(
          pan.current.y + (e.clientY - last.y) / camera.zoom,
          size.height,
        ),
      };
      last = { x: e.clientX, y: e.clientY };
      apply(now.current, camera.zoom / now.current.fit);
      invalidate();
    };
    const up = () => {
      last = null;
      canvas.style.cursor = "grab";
    };
    canvas.addEventListener("pointerdown", down);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
    return () => {
      canvas.style.cursor = "";
      canvas.removeEventListener("pointerdown", down);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
    };
  }, [hand, full, store, camera, controls, invalidate]);

  // The mouse wheel takes over from a button press
  useEffect(() => {
    const stop = () => {
      zoomGoal.current = null;
    };
    controls?.addEventListener("start", stop);
    return () => controls?.removeEventListener("start", stop);
  }, [controls]);

  useEffect(() => {
    if (!zoomTo.n || !now.current) return;
    const from = zoomGoal.current ?? camera.zoom / now.current.fit;
    const next = zoomTo.to === "in" ? from * 1.25 : from / 1.25;
    zoomGoal.current = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, next));
    invalidate();
  }, [zoomTo, camera, invalidate]);

  useFrame((_, dt) => {
    const [from, to] = [now.current, goal.current];
    if (
      !from ||
      !to ||
      (from === to &&
        zoomGoal.current === null &&
        !recentre.current &&
        aside.current.now === aside.current.goal)
    ) {
      moving.current = false;
      return;
    }
    const k = step(dt, !moving.current);
    moving.current = true;
    const mix = (a: number, b: number) => a + (b - a) * k;

    let zoom = camera.zoom / from.fit;
    if (zoomGoal.current !== null) {
      zoom = mix(zoom, zoomGoal.current);
      if (Math.abs(zoomGoal.current - zoom) < 1e-3) {
        zoom = zoomGoal.current;
        zoomGoal.current = null;
      }
    }
    const { now: was, goal: target } = aside.current;
    aside.current.now =
      Math.abs(target - was) < 0.5 ? target : mix(was, target);
    if (recentre.current) {
      const { x, y } = pan.current;
      const near = Math.hypot(x, y) < 0.01;
      pan.current = near ? { x: 0, y: 0 } : { x: mix(x, 0), y: mix(y, 0) };
      recentre.current = !near;
    }
    const there =
      Math.abs(to.az - from.az) < 1e-3 && Math.abs(to.fit - from.fit) < 0.05;
    apply(
      there
        ? to
        : {
            az: mix(from.az, to.az),
            el: mix(from.el, to.el),
            x: mix(from.x, to.x),
            y: mix(from.y, to.y),
            fit: mix(from.fit, to.fit),
          },
      zoom,
    );
    invalidate();
  });

  return (
    <OrbitControls
      makeDefault
      enableRotate={false}
      enablePan={false}
      enableDamping={false}
      zoomSpeed={0.6}
    />
  );
}

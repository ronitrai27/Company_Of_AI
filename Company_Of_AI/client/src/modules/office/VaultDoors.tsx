"use client";

// The doors of the Vault. They stay open while its dialog is open, and open once for every saved file.
// Each design has its own doors or drawers; the model gives their shape and hinge (infra/blender/decor_items.py),
// this file says how they move.
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useRef } from "react";
import type { Group, Mesh, MeshBasicMaterial } from "three";
import { DOOR_TIME, useOfficeDialog } from "@/modules/vault/store";

const LOOK_INSIDE = 0.7; // seconds the doors stay open after a save

type Move = {
  name: string;
  /** swing to the side: how far, in radians; below 0 has the hinge on the left */
  swing?: number;
  /** pull out, in metres */
  pull?: number;
  /** turn like a wheel, in radians */
  spin?: number;
  /** the part of the opening time in which it moves: 0 to 1 */
  from: number;
  to: number;
  /** sits on this door and moves along with it */
  on?: string;
};

const MOVES: Record<string, Move[]> = {
  // the lowest comes out furthest, so all three can be looked into
  original: [
    { name: "drawer_1", pull: 0.5, from: 0, to: 0.75 },
    { name: "drawer_2", pull: 0.34, from: 0.12, to: 0.87 },
    { name: "drawer_3", pull: 0.18, from: 0.25, to: 1 },
  ],
  lockers: [
    { name: "door_1", swing: -1.95, from: 0, to: 0.76 },
    { name: "door_2", swing: -1.85, from: 0.12, to: 0.88 },
    { name: "door_3", swing: -1.75, from: 0.24, to: 1 },
  ],
  oak: [
    { name: "door_left", swing: -1.95, from: 0, to: 0.9 },
    { name: "door_right", swing: 1.95, from: 0.1, to: 1 },
  ],
  safe: [
    { name: "door", swing: -1.95, from: 0.3, to: 1 },
    { name: "wheel", spin: -4.2, from: 0, to: 0.4, on: "door" },
  ],
};

export type Part = { mesh: Mesh; material: MeshBasicMaterial };

const calm = () =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const smooth = (t: number) => t * t * (3 - 2 * t);

export function VaultDoors({
  item,
  parts,
}: {
  item: string;
  parts: Record<string, Part>;
}) {
  const invalidate = useThree((s) => s.invalidate);
  const doors = useRef<Record<string, Group | null>>({});
  const open = useRef(0); // 0 shut, 1 open
  const visit = useRef<number[]>([]); // where the doors still have to go after a save, before they rest
  const held = useRef(0); // seconds they have waited there
  const last = useRef(0); // when the last frame was

  useEffect(
    () =>
      useOfficeDialog.subscribe((now, before) => {
        // open already? then a save shuts them on the new file, and they open again
        if (now.saves !== before.saves) {
          visit.current = [now.unlocked ? 0 : 1];
          held.current = 0;
        }
        invalidate();
      }),
    [invalidate],
  );

  useFrame(() => {
    const now = performance.now();
    // a slow moment in the browser must not make the doors jump
    const passed = Math.min(0.05, (now - last.current) / 1000);
    last.current = now;

    const rest = useOfficeDialog.getState().unlocked ? 1 : 0;
    const goal = visit.current[0] ?? rest;
    const step = calm() ? 1 : passed / DOOR_TIME;
    open.current =
      goal > open.current
        ? Math.min(goal, open.current + step)
        : Math.max(goal, open.current - step);
    if (visit.current.length && open.current === goal) {
      held.current += passed;
      if (goal === 0 || held.current > LOOK_INSIDE) visit.current = [];
    }
    if (visit.current.length || open.current !== rest) invalidate();

    for (const move of MOVES[item] ?? []) {
      const door = doors.current[move.name];
      if (!door) continue;
      const t = (open.current - move.from) / (move.to - move.from);
      const k = smooth(Math.min(1, Math.max(0, t)));
      door.rotation.y = (move.swing ?? 0) * k;
      door.rotation.z = (move.spin ?? 0) * k;
      door.position.z = door.userData.shut + (move.pull ?? 0) * k;
    }
  });

  const draw = (move: Move, base: Mesh["position"] | null) => {
    const part = parts[move.name];
    if (!part) return null;
    const at = part.mesh.position.clone();
    if (base) at.sub(base);
    return (
      <group
        key={move.name}
        ref={(group) => {
          doors.current[move.name] = group;
        }}
        position={at}
        userData={{ shut: at.z }}
      >
        <mesh geometry={part.mesh.geometry} material={part.material} />
        {MOVES[item]
          .filter((m) => m.on === move.name)
          .map((m) => draw(m, part.mesh.position))}
      </group>
    );
  };

  return MOVES[item]?.filter((m) => !m.on).map((m) => draw(m, null));
}

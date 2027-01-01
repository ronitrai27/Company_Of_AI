"use client";

// One changeable thing in the office. Its light and its shadow are baked for exactly this place
// (infra/blender/build_decor.py), so like the room it needs no lighting maths.
import { useGLTF } from "@react-three/drei";
import { type ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  ClampToEdgeWrapping,
  type Group,
  LinearFilter,
  type Mesh,
  MeshBasicMaterial,
  type MeshStandardMaterial,
} from "three";
import { seesLeftWall } from "./baked";
import { modelOf, type Slot } from "./decor";
import { type Part, VaultDoors } from "./VaultDoors";

const POP = 0.45; // seconds a new item takes to appear

/** 0 to 1 with a little swing past the end. */
const springy = (t: number) => 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2;

export function DecorModel({
  slot,
  item,
  pop,
  lit,
  onHover,
  onClick,
}: {
  slot: Slot;
  item: string;
  /** grow into place, for an item that was just chosen */
  pop: boolean;
  /** brighter, because the mouse is on it */
  lit: boolean;
  onHover: (hot: boolean) => void;
  onClick: () => void;
}) {
  const { scene } = useGLTF(modelOf(slot.id, item));
  const invalidate = useThree((s) => s.invalidate);
  const all = useRef<Group>(null);
  const grow = useRef<Group>(null);
  const [born] = useState(() => (pop ? performance.now() : 0));
  const done = useRef(false);
  const parts = useMemo(() => partsOf(scene), [scene]);

  useEffect(
    () => () => {
      for (const { material } of Object.values(parts)) material.dispose();
    },
    [parts],
  );

  useEffect(() => {
    for (const [name, { material }] of Object.entries(parts))
      if (!isShadow(name)) material.color.setScalar(lit ? 1.12 : 1);
    invalidate();
  }, [lit, parts, invalidate]);

  useFrame(({ camera }) => {
    if (!all.current || !grow.current) return;
    const wall = seesLeftWall(camera);
    if (slot.leftWall) all.current.visible = wall;
    const onWall = all.current.getObjectByName("shadow_left");
    if (onWall) onWall.visible = wall;

    if (done.current) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const t = calm ? 1 : Math.min(1, (performance.now() - born) / 1000 / POP);
    grow.current.scale.setScalar(Math.max(0.01, springy(t)));
    for (const [name, { material }] of Object.entries(parts))
      if (isShadow(name)) material.opacity = t;
    done.current = t === 1;
    if (!done.current) invalidate();
  });

  /** The mouse also finds things that are hidden, so those must not answer. */
  const answers = (e: ThreeEvent<PointerEvent | MouseEvent>) => {
    if (!all.current?.visible) return false;
    e.stopPropagation();
    return true;
  };

  const [x, y, z] = slot.at;
  return (
    <group ref={all}>
      {Object.entries(parts)
        .filter(([name]) => isShadow(name))
        .map(([name, { mesh, material }]) => (
          <mesh
            key={name}
            name={name}
            geometry={mesh.geometry}
            material={material}
            raycast={() => null}
          />
        ))}
      {/* it grows from the place where it stands */}
      <group ref={grow} position={slot.at}>
        {/* biome-ignore lint/a11y/noStaticElementInteractions: three.js object, not a DOM element */}
        <group
          position={[-x, -y, -z]}
          onPointerOver={(e) => answers(e) && onHover(true)}
          onPointerOut={() => onHover(false)}
          onClick={(e) => answers(e) && onClick()}
        >
          <mesh
            geometry={parts.item.mesh.geometry}
            material={parts.item.material}
          />
          {slot.id === "vault" && <VaultDoors item={item} parts={parts} />}
          {item === "aquarium" && <TankGlass at={slot.at} />}
        </group>
      </group>
    </group>
  );
}

const isShadow = (name: string) => name.startsWith("shadow");

/** A baked picture cannot be seen through, so the aquarium's glass is added here. Sizes: decor_items.py. */
const TankGlass = ({ at: [x, y, z] }: { at: Slot["at"] }) => (
  <mesh position={[x, y + 1.13, z]} renderOrder={2} raycast={() => null}>
    <boxGeometry args={[0.47, 0.76, 1.98]} />
    <meshBasicMaterial
      color="#cfeaf6"
      transparent
      opacity={0.14}
      depthWrite={false}
      toneMapped={false}
    />
  </mesh>
);

/**
 * The file has the thing itself ("item") and its shadow on the floor and walls ("shadow", "shadow_left").
 * A vault also has its doors, each with its own name.
 */
function partsOf(scene: Group) {
  const parts: Record<string, Part> = {};
  scene.traverse((o) => {
    const mesh = o as Mesh;
    if (!mesh.isMesh) return;
    const { map } = mesh.material as MeshStandardMaterial;
    const shadow = isShadow(mesh.name);
    if (map && !shadow) map.anisotropy = 8;
    if (map && shadow) {
      // smaller copies would mix the pieces that lie side by side in this picture
      map.generateMipmaps = false;
      map.minFilter = LinearFilter;
      map.wrapS = map.wrapT = ClampToEdgeWrapping;
      map.needsUpdate = true;
    }
    parts[mesh.name] = {
      mesh,
      material: new MeshBasicMaterial({
        map,
        toneMapped: false,
        transparent: shadow,
        depthWrite: !shadow,
      }),
    };
  });
  return parts;
}

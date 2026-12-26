"use client";

// One agent on the hill. It has no idea what it is doing: every frame it copies its `pose` onto the model,
// and the GSAP timelines in acts.ts change the numbers in that pose.
import { useGLTF } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import gsap from "gsap";
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import {
  BufferGeometry,
  CanvasTexture,
  type Group,
  type Mesh,
  type MeshStandardMaterial,
  SRGBColorSpace,
} from "three";
import { armGeometry, bendArm } from "@/modules/office/arm";
import { Label } from "@/modules/office/Label";
import type { Pose, Role } from "./cast";
import { ground } from "./hill";

export const MODELS = ["/models/agents.glb", "/models/agents_soon.glb"];

export function Actor({
  role,
  pose,
  children,
}: {
  role: Role;
  pose: Pose;
  /** things in their hands or lap */
  children?: ReactNode;
}) {
  const [team, soon] = useGLTF(MODELS);
  const nodes = { ...team.nodes, ...soon.nodes };
  const { id } = role;
  const part = (name: string) => nodes[`${id}_${name}`] as Mesh;
  const skin = part("body").material as MeshStandardMaterial;

  const root = useRef<Group>(null);
  const body = useRef<Group>(null);
  const things = useRef<Group>(null);
  const feet = useRef<(Mesh | null)[]>([]);
  const eyes = useRef<(Mesh | null)[]>([]);
  const blades = useRef<Mesh>(null);
  const shadow = useRef<Mesh>(null);
  const [hot, setHot] = useState(false);
  const arms = useMemo(() => [armGeometry(), armGeometry()], []);

  // the propeller is part of Dev's cap: cut it off, so that it can turn
  const sign = part("sign").geometry;
  const [cap, propeller] = useMemo(
    () => (id === "dev" ? cutAt(sign, 1.37) : [sign, null]),
    [id, sign],
  );

  useEffect(
    () => () => {
      for (const arm of arms) arm.dispose();
    },
    [arms],
  );

  useEffect(() => {
    document.body.style.cursor = hot ? "pointer" : "";
    return () => {
      document.body.style.cursor = "";
    };
  }, [hot]);

  useFrame((_, delta) => {
    if (!root.current || !body.current || !shadow.current) return;
    const p = pose;
    const y = ground(p.x, p.z);
    const swing = Math.sin(p.step);
    const air = p.drop + p.hop + p.jump;

    root.current.position.set(p.x, y, p.z);
    root.current.rotation.y = p.face + p.spin;
    root.current.visible = p.shown > 0;

    body.current.position.y = air + Math.abs(swing) * 0.045 * p.walk;
    body.current.rotation.set(
      p.nod + 0.05 * p.walk,
      0,
      p.lean + swing * 0.06 * p.walk,
    );
    const breath = Math.sin(p.breath) * 0.008;
    const tall = 1 + p.stretch + breath;
    body.current.scale.set(1 / Math.sqrt(tall), tall, 1 / Math.sqrt(tall));

    things.current?.position.setY(p.drop);

    feet.current.forEach((foot, i) => {
      if (!foot) return;
      const turn = p.step + (i ? Math.PI : 0);
      foot.position.set(
        0,
        air + Math.max(0, Math.sin(turn)) * 0.1 * p.walk + 0.1 * p.sit,
        -Math.cos(turn) * 0.13 * p.walk + 0.24 * p.sit,
      );
      foot.rotation.x = -0.95 * p.sit;
    });

    eyes.current.forEach((eye) => {
      eye?.scale.setY(Math.max(0.08, (1 - p.blink) * (1 - 0.5 * p.smile)));
    });

    for (const [i, side] of ([1, -1] as const).entries()) {
      const a = side === 1 ? p.left : p.right;
      const sway = swing * side * 0.16 * p.walk * (a.held ? 0.15 : 1);
      bendArm(
        arms[i],
        side,
        role.shoulder,
        {
          elbow: [a.ex, a.ey, a.ez + sway / 2],
          hand: [a.hx, a.hy, a.hz + sway],
        },
        role.arm,
      );
    }

    if (blades.current) blades.current.rotation.y += delta * (3 + 12 * p.walk);

    // the shadow stays on the grass, tilted with the hill, and gets thinner when they jump
    const dx = ground(p.x + 0.4, p.z) - ground(p.x - 0.4, p.z);
    const dz = ground(p.x, p.z + 0.4) - ground(p.x, p.z - 0.4);
    shadow.current.rotation.set(
      -Math.PI / 2 - Math.atan(dz / 0.8),
      Math.atan(dx / 0.8) * -1,
      0,
    );
    shadow.current.position.set(p.x + 0.28, y + 0.03, p.z - 0.14);
    const fade = 1 / (1 + air * 1.6);
    (shadow.current.material as MeshStandardMaterial).opacity =
      fade * (p.shown > 0 ? 1 : 0);
  });

  function greet() {
    gsap
      .timeline({ overwrite: "auto" })
      .to(pose, { jump: 0.55, duration: 0.3, ease: "power2.out" })
      .to(pose, { spin: `+=${Math.PI * 2}`, duration: 0.62 }, 0)
      .to(pose, { jump: 0, duration: 0.32, ease: "power2.in" }, 0.3)
      .fromTo(
        pose,
        { stretch: -0.16 },
        { stretch: 0, duration: 0.7, ease: "elastic.out(1.1, 0.4)" },
      )
      .set(pose, { spin: 0 });
  }

  const wide = part("body").geometry.boundingBox?.max.x ?? 0.5;

  return (
    <>
      <mesh ref={shadow} scale={[wide * 4.4, wide * 3, 1]} renderOrder={1}>
        <planeGeometry />
        <meshBasicMaterial map={softSpot()} transparent depthWrite={false} />
      </mesh>
      <group ref={root}>
        {/* biome-ignore lint/a11y/noStaticElementInteractions: three.js object, not a DOM element */}
        <group
          ref={body}
          onPointerOver={(e) => {
            e.stopPropagation();
            setHot(true);
          }}
          onPointerOut={() => setHot(false)}
          onClick={(e) => {
            e.stopPropagation();
            greet();
          }}
        >
          <mesh geometry={part("body").geometry} material={skin} />
          <mesh
            geometry={cap}
            material={part("sign").material}
            position={part("sign").position}
          />
          {propeller && (
            <mesh
              ref={blades}
              geometry={propeller}
              material={part("sign").material}
              position={[0, 0, 0.04]}
            />
          )}
          {["eye_l", "eye_r"].map((name, i) => (
            <mesh
              key={name}
              ref={(mesh) => {
                eyes.current[i] = mesh;
              }}
              geometry={part(name).geometry}
              material={part(name).material}
              position={part(name).position}
            />
          ))}
          {arms.map((geometry, i) => (
            <mesh
              key={i === 0 ? "left" : "right"}
              geometry={geometry}
              material={skin}
            />
          ))}
        </group>
        {["foot_l", "foot_r"].map((name, i) => (
          <mesh
            key={name}
            ref={(mesh) => {
              feet.current[i] = mesh;
            }}
            geometry={part(name).geometry}
            material={skin}
          />
        ))}
        <group ref={things}>{children}</group>
        {hot && (
          <Label
            at={[0, role.height + 0.25, 0]}
            text={`${role.name}, ${role.job}`}
            dot={role.color}
            hot={false}
          />
        )}
      </group>
    </>
  );
}

/** Splits a shape in two at a height: what is below, and what is above (moved so it turns on its own middle). */
function cutAt(whole: BufferGeometry, height: number) {
  const index = whole.index?.array ?? [];
  const at = whole.getAttribute("position");
  const halves: number[][] = [[], []];
  for (let i = 0; i < index.length; i += 3) {
    const face = [index[i], index[i + 1], index[i + 2]];
    halves[face.every((v) => at.getY(v) > height) ? 1 : 0].push(...face);
  }
  return halves.map((faces, i) => {
    const half = new BufferGeometry();
    for (const [name, values] of Object.entries(whole.attributes))
      half.setAttribute(name, i ? values.clone() : values);
    half.setIndex(faces);
    if (i) half.translate(0, 0, -0.04);
    return half;
  });
}

let spot: CanvasTexture | null = null;
/** Dark right under the feet, with a softer tail to the right: the sun is on the left. */
function softSpot() {
  if (spot) return spot;
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 128;
  const c = canvas.getContext("2d");
  if (c) {
    for (const [x, y, r, dark] of [
      [150, 58, 100, 0.42],
      [96, 72, 62, 0.62],
    ]) {
      c.setTransform(1, 0, 0, 0.55, 0, y * 0.45);
      const fade = c.createRadialGradient(x, y, r * 0.1, x, y, r);
      fade.addColorStop(0, `rgba(22,44,10,${dark})`);
      fade.addColorStop(0.5, `rgba(22,44,10,${dark * 0.55})`);
      fade.addColorStop(1, "rgba(22,44,10,0)");
      c.fillStyle = fade;
      c.fillRect(0, -128, 256, 400);
    }
  }
  spot = new CanvasTexture(canvas);
  spot.colorSpace = SRGBColorSpace;
  return spot;
}

useGLTF.preload(MODELS);

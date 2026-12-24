"use client";

// One agent: the body from agents.glb plus two soft arms. Standing still draws no frames. A blink, a turn or
// a gesture draws frames only until it is over.
import { useGLTF } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CanvasTexture,
  type Group,
  type Mesh,
  type MeshStandardMaterial,
  Vector3,
} from "three";
import type { AgentLook, Moment } from "./agents";
import { type ArmPose, armGeometry, bendArm, type Point } from "./arm";
import { Label } from "./Label";

const URL = "/models/agents.glb";
const MOVE = 0.32; // seconds to get into a gesture, and out of it
const BLINK = 0.16;
const SIZE = 1.12; // a little bigger than life, so they are easy to see and click

const calm = () =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** 0 to 1 with a little swing past the end, which makes it feel alive. */
const springy = (t: number) => 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2;
const smooth = (t: number) => t * t * (3 - 2 * t);

const mix = (a: Point, b: Point, k: number): Point => [
  a[0] + (b[0] - a[0]) * k,
  a[1] + (b[1] - a[1]) * k,
  a[2] + (b[2] - a[2]) * k,
];
const mixPose = (a: ArmPose, b: ArmPose | undefined, k: number): ArmPose =>
  b ? { elbow: mix(a.elbow, b.elbow, k), hand: mix(a.hand, b.hand, k) } : a;

export function Agent({
  look,
  onGreet,
  called,
}: {
  look: AgentLook;
  /** called on a click; return false to ignore it */
  onGreet: () => boolean;
  /** goes up each time the agent is called from the bar; 0 = not called */
  called: number;
}) {
  const { nodes, materials } = useGLTF(URL);
  const invalidate = useThree((s) => s.invalidate);
  const [hot, setHot] = useState(false);

  const root = useRef<Group>(null);
  const body = useRef<Group>(null);
  const thumb = useRef<Mesh>(null);
  const eyes = useRef<(Mesh | null)[]>([]);
  const arms = useMemo(() => [armGeometry(), armGeometry()], []);

  const turns = useRef(0); // which gesture comes next
  const gesture = useRef<{ n: number; start: number } | null>(null);
  const blink = useRef(0); // when the last blink began
  const settled = useRef(false); // arms are in the rest pose

  const skin = materials[look.id] as MeshStandardMaterial;
  const part = (name: string) => nodes[`${look.id}_${name}`] as Mesh;

  useEffect(
    () => () => {
      for (const arm of arms) arm.dispose();
    },
    [arms],
  );

  const greet = useCallback(() => {
    gesture.current = {
      n: turns.current++ % look.gestures.length,
      start: performance.now(),
    };
    invalidate();
  }, [look, invalidate]);

  useEffect(() => {
    if (called) greet();
  }, [called, greet]);

  // Blink now and then
  useEffect(() => {
    if (calm()) return;
    let timer: ReturnType<typeof setTimeout>;
    const next = () => {
      timer = setTimeout(
        () => {
          blink.current = performance.now();
          invalidate();
          next();
        },
        2500 + Math.random() * 4500,
      );
    };
    next();
    return () => clearTimeout(timer);
  }, [invalidate]);

  // Unmounting while the mouse is on an agent must not leave the pointer cursor behind
  useEffect(() => {
    document.body.style.cursor = hot ? "pointer" : "";
    invalidate();
    return () => {
      document.body.style.cursor = "";
    };
  }, [hot, invalidate]);

  useFrame(({ camera }) => {
    if (!root.current || !body.current) return;
    const now = performance.now();

    // always face the person watching
    const eye = camera.getWorldDirection(direction);
    root.current.rotation.y = Math.atan2(-eye.x, -eye.z) * 0.85;

    let moment: Moment = {};
    let k = 0;
    const g = gesture.current;
    if (g) {
      const { seconds, at } = look.gestures[g.n];
      const t = (now - g.start) / 1000;
      if (t >= seconds) gesture.current = null;
      else {
        moment = at(calm() ? 0 : t);
        k = Math.min(
          springy(Math.min(1, t / MOVE)),
          smooth(Math.min(1, (seconds - t) / MOVE)),
        );
      }
      invalidate();
    }

    if (g || !settled.current) {
      const { shoulder, arm, rest } = look;
      bendArm(arms[0], 1, shoulder, mixPose(rest, moment.left, k), arm);
      bendArm(arms[1], -1, shoulder, mixPose(rest, moment.right, k), arm);
      settled.current = !gesture.current;

      const stretch = (moment.stretch ?? 0) * k;
      body.current.position.y = (moment.jump ?? 0) * Math.max(0, k);
      body.current.rotation.set(
        (moment.nod ?? 0) * k,
        0,
        (moment.lean ?? 0) * k,
      );
      body.current.scale.set(1 - stretch / 2, 1 + stretch, 1 - stretch / 2);

      if (thumb.current) {
        const size = (moment.thumb ?? 0) * Math.max(0, k);
        const { hand } = mixPose(rest, moment.left, k);
        thumb.current.visible = size > 0.05;
        thumb.current.scale.setScalar(size || 0.001);
        thumb.current.position.set(hand[0] - 0.03, hand[1] + arm[2], hand[2]);
      }
    }

    const since = (now - blink.current) / 1000 / BLINK;
    const closing = since < 1 ? Math.sin(since * Math.PI) : 0;
    if (since < 1) invalidate();
    const happy = 1 - (moment.smile ?? 0) * 0.45 * Math.max(0, k);
    eyes.current.forEach((mesh, i) => {
      const winking = moment.wink && i === 0;
      mesh?.scale.setY(Math.max(0.1, winking ? 0.1 : happy - closing));
    });
  });

  return (
    <group ref={root} position={look.place} scale={SIZE}>
      <Shadow size={part("body").geometry.boundingBox?.max.x ?? 0.5} />
      {/* biome-ignore lint/a11y/noStaticElementInteractions: three.js object, not a DOM element */}
      <group
        ref={body}
        name={look.id}
        onPointerOver={(e) => {
          e.stopPropagation();
          setHot(true);
        }}
        onPointerOut={() => setHot(false)}
        onClick={(e) => {
          e.stopPropagation();
          if (onGreet()) greet();
        }}
      >
        {["body", "sign", "foot_l", "foot_r"].map((name) => (
          <mesh
            key={name}
            geometry={part(name).geometry}
            material={part(name).material}
            position={part(name).position}
          />
        ))}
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
        {look.id === "rox" && (
          <mesh
            ref={thumb}
            visible={false}
            rotation={[0, 0, 0.2]}
            material={skin}
          >
            <capsuleGeometry args={[0.062, 0.1, 6, 14]} />
          </mesh>
        )}
      </group>
      {hot && (
        <Label
          at={[0, look.height + 0.22, 0]}
          text={`${look.name}, ${look.job}`}
          dot={look.color}
          hot={false}
        />
      )}
    </group>
  );
}

const direction = new Vector3();

let shadowTexture: CanvasTexture | null = null;
/** A soft dark spot, painted once and shared by everyone. */
function softSpot() {
  if (shadowTexture) return shadowTexture;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 128;
  const c = canvas.getContext("2d");
  if (c) {
    const fade = c.createRadialGradient(64, 64, 10, 64, 64, 64);
    fade.addColorStop(0, "rgba(30,28,36,0.5)");
    fade.addColorStop(0.55, "rgba(30,28,36,0.28)");
    fade.addColorStop(1, "rgba(30,28,36,0)");
    c.fillStyle = fade;
    c.fillRect(0, 0, 128, 128);
  }
  shadowTexture = new CanvasTexture(canvas);
  return shadowTexture;
}

function Shadow({ size }: { size: number }) {
  return (
    <mesh
      position={[0, 0.02, 0]}
      rotation={[-Math.PI / 2, 0, 0]}
      scale={[size * 2.7, size * 2.3, 1]}
    >
      <planeGeometry />
      <meshBasicMaterial
        map={softSpot()}
        transparent
        depthWrite={false}
        toneMapped={false}
      />
    </mesh>
  );
}

useGLTF.preload(URL);

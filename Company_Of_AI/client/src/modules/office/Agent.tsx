"use client";

// One agent: the body from agents.glb plus two soft arms, all covered in tiny feathers (feathers.ts).
// Standing still draws no frames. A blink, a turn or a gesture draws frames only until it is over. On a call with you it
// moves while somebody talks, at half the usual frames (talk.ts says how).
import { useGLTF } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import {
  type RefObject,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  type Camera,
  CanvasTexture,
  type Group,
  type Mesh,
  type MeshStandardMaterial,
  Vector3,
} from "three";
import { useVoice } from "@/modules/voice/store";
import type { AgentLook, Moment } from "./agents";
import { type ArmPose, armGeometry, bendArm } from "./arm";
import { growFeathers } from "./feathers";
import { Label } from "./Label";
import type { Pose } from "./meeting";
import { atRest, type Bearing, bearing, mixBearing, mixPose } from "./talk";

const URL = "/models/agents.glb";
const MOVE = 0.32; // seconds to get into a gesture, and out of it
const BLINK = 0.16;
const EASE = 8; // how quickly it goes from listening to talking and so on
const CALL_FRAME_MS = 33;
const SIZE = 1.12; // a little bigger than life, so they are easy to see and click

/** Asked for less motion in the settings of the computer. */
export const calm = () =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** 0 to 1 with a little swing past the end, which makes it feel alive. */
const springy = (t: number) => 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2;
const smooth = (t: number) => t * t * (3 - 2 * t);

/** The turn that faces the person watching. */
export function facing(camera: Camera) {
  const eye = camera.getWorldDirection(direction);
  return Math.atan2(-eye.x, -eye.z) * SIDEWAYS;
}
const SIDEWAYS = 0.85; // a little past you, which looks less stiff

export function Agent({
  look,
  onGreet,
  called,
  waved = 0,
  size = SIZE,
  pose,
}: {
  look: AgentLook;
  /** called on a click; return false to ignore it */
  onGreet: () => boolean;
  /** goes up each time the agent is called from the bar; 0 = not called */
  called: number;
  /** goes up each time you call them with your voice */
  waved?: number;
  size?: number;
  /** where they are right now, for someone who walks; null hides them. Without it they stand at their place */
  pose?: () => Pose | null;
}) {
  const { nodes, materials } = useGLTF(URL);
  const invalidate = useThree((s) => s.invalidate);
  const [hot, setHot] = useState(false);

  const root = useRef<Group>(null);
  const body = useRef<Group>(null);
  const thumb = useRef<Mesh>(null);
  const eyes = useRef<(Mesh | null)[]>([]);
  const feet = useRef<(Mesh | null)[]>([]);
  const shadow = useRef<Mesh>(null);
  const arms = useMemo(() => [armGeometry(), armGeometry()], []);

  const turns = useRef(0); // which gesture comes next
  const gesture = useRef<{ n: number; start: number } | null>(null);
  const blink = useRef(0); // when the last blink began
  const settled = useRef(false); // arms are in the rest pose
  const held = useRef<Bearing | null>(null); // how it holds itself on a call; null: not on one
  const clock = useRef({ t: 0, last: 0 }); // of the call
  const mood = useVoice(({ call }) =>
    call?.agent === look.id ? call.mood : null,
  );

  const skin = materials[look.id] as MeshStandardMaterial;
  skin.roughness = 1; // down does not shine
  const part = (name: string) => nodes[`${look.id}_${name}`] as Mesh;

  const feathers = useMemo(() => {
    const mesh = (name: string) => nodes[`${look.id}_${name}`] as Mesh;
    const details = ["sign", "eye_l", "eye_r"].map(mesh);
    return growFeathers(skin.color, mesh("body"), details);
  }, [nodes, skin, look.id]);

  useEffect(() => {
    settled.current = false; // new feathers have not been laid on the arms yet
    invalidate();
    return () => feathers.dispose();
  }, [feathers, invalidate]);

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

  useEffect(() => {
    if (!waved) return;
    const n = look.gestures.findIndex((g) => g.name.includes("wave"));
    gesture.current = { n: Math.max(0, n), start: performance.now() };
    invalidate();
  }, [waved, look, invalidate]);

  // On a call: frames while somebody talks, and none while it is quiet
  useEffect(() => {
    if (mood) held.current ??= atRest(look);
    clock.current.last = performance.now();
    invalidate();
    if (!mood || mood === "quiet" || calm()) return;
    const frames = setInterval(() => invalidate(), CALL_FRAME_MS);
    return () => clearInterval(frames);
  }, [mood, look, invalidate]);

  // While you talk it waves, or does another of its gestures, now and then
  useEffect(() => {
    if (mood !== "listening" || calm()) return;
    let timer: ReturnType<typeof setTimeout>;
    const later = (least: number, more: number) => {
      timer = setTimeout(
        () => {
          const n = Math.floor(Math.random() * look.gestures.length);
          gesture.current ??= { n, start: performance.now() };
          invalidate();
          later(4000, 3000);
        },
        least + Math.random() * more,
      );
    };
    later(1000, 1500);
    return () => clearTimeout(timer);
  }, [mood, look, invalidate]);

  // Back at their place after a walk: stand still, exactly there
  const walking = pose !== undefined;
  useEffect(() => {
    if (walking || !root.current) return;
    root.current.position.set(...look.place);
    root.current.rotation.set(0, root.current.rotation.y, 0);
    ["foot_l", "foot_r"].forEach((name, i) => {
      const { position } = nodes[`${look.id}_${name}`];
      feet.current[i]?.position.copy(position);
    });
    shadow.current?.position.setY(0.02);
    settled.current = false;
    invalidate();
  }, [walking, look, nodes, invalidate]);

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

    if (held.current) {
      const c = clock.current;
      const seconds = Math.min(0.1, (now - c.last) / 1000);
      c.last = now;
      if (!calm()) c.t += seconds;
      const wanted = mood ? bearing(look, mood, c.t) : atRest(look);
      const k = 1 - Math.exp(-seconds * EASE);
      held.current = mixBearing(held.current, wanted, k);
      const { toYou } = held.current;
      const there = Math.abs(toYou - wanted.toYou) < 0.01;
      if (!mood && there) held.current = null;
      else if (!there || (mood === "quiet" && !calmed(held.current, wanted)))
        invalidate();
      settled.current = false;
    }
    const base = held.current ?? atRest(look);

    let writing: Pose["writing"];
    if (pose) {
      const p = pose();
      writing = p?.writing;
      root.current.visible = p !== null;
      if (!p) return;
      root.current.position.set(p.x, p.y, p.z);
      root.current.rotation.set(0, p.turn, p.sway);
      p.feet.forEach(({ ahead, up }, i) => {
        feet.current[i]?.position.set(0, up, ahead);
      });
      // the shadow stays on the floor
      shadow.current?.position.setY(0.02 - p.y / size);
    } else {
      const all = 1 + (1 / SIDEWAYS - 1) * base.toYou;
      root.current.rotation.y = facing(camera) * all;
    }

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

    if (writing) {
      k = writing.reach;
      moment = { right: atBoard(look, writing.stroke) };
    }

    if (g || writing || !settled.current) {
      const { shoulder, arm } = look;
      bendArm(arms[0], 1, shoulder, mixPose(base.left, moment.left, k), arm);
      bendArm(arms[1], -1, shoulder, mixPose(base.right, moment.right, k), arm);
      feathers.follow(arms);
      settled.current = !gesture.current && !writing;

      const stretch = (moment.stretch ?? 0) * k;
      body.current.position.y = (moment.jump ?? 0) * Math.max(0, k);
      body.current.rotation.set(
        base.nod + (moment.nod ?? 0) * k,
        0,
        base.lean + (moment.lean ?? 0) * k,
      );
      body.current.scale.set(1 - stretch / 2, 1 + stretch, 1 - stretch / 2);

      if (thumb.current) {
        const size = (moment.thumb ?? 0) * Math.max(0, k);
        const { hand } = mixPose(base.left, moment.left, k);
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
    <group ref={root} position={look.place} scale={size} visible={!pose}>
      <Shadow
        mesh={shadow}
        size={part("body").geometry.boundingBox?.max.x ?? 0.5}
      />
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
        {["body", "sign"].map((name) => (
          <mesh
            key={name}
            geometry={part(name).geometry}
            material={part(name).material}
            position={part(name).position}
          />
        ))}
        {["foot_l", "foot_r"].map((name, i) => (
          <mesh
            key={name}
            ref={(mesh) => {
              feet.current[i] = mesh;
            }}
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
        <primitive object={feathers.mesh} />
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

/** The hands and the head have come to rest. */
const calmed = (a: Bearing, b: Bearing) =>
  Math.abs(a.nod - b.nod) + Math.abs(a.lean - b.lean) < 0.005 &&
  [a.left, a.right].every((arm) =>
    arm.hand.every((v, i) => Math.abs(v - b.left.hand[i]) < 0.005),
  );

/** The right hand up at the board, in small strokes. */
const atBoard = ({ shoulder: [x, y] }: AgentLook, stroke: number): ArmPose => ({
  elbow: [x + 0.12, y + 0.08, 0.3],
  hand: [
    x + Math.sin(stroke) * 0.1,
    y + 0.36 + Math.sin(stroke * 2.3) * 0.05,
    0.52,
  ],
});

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

function Shadow({
  size,
  mesh,
}: {
  size: number;
  mesh: RefObject<Mesh | null>;
}) {
  return (
    <mesh
      ref={mesh}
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

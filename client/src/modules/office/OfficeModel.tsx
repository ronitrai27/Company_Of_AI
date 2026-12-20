"use client";

// The office as baked in Blender (infra/blender/build_office.py -> public/models/office.glb).
// Lighting, soft shadows and textures are already painted into the model's textures, so every mesh uses
// MeshBasicMaterial: no lighting maths per frame. Live content (boards, screens, sign, padlock, glass)
// is drawn on top here, at the same coordinates as the Blender layout.
import { RoundedBox, useGLTF } from "@react-three/drei";
import { type ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  type Group,
  type Mesh,
  MeshBasicMaterial,
  type MeshStandardMaterial,
  type Object3D,
} from "three";
import { Label } from "./Label";
import {
  canvasTexture,
  drawDoorSign,
  drawNoticeBoard,
  drawPlanBoard,
  drawScreen,
  drawWindow,
} from "./textures";

const URL = "/models/office.glb";

// layout constants (must match build_office.py / Room.tsx)
const FLOOR = 10.4;
const WALL_H = 3.2;
const WALL_T = 0.3;
const H = FLOOR / 2;
const T = WALL_T / 2;
const MGR = { x0: H, x1: H + 4.2, z0: -H, z1: -H + 4.3 };
const WALL_Z = -FLOOR / 2 + WALL_T + 0.02 - 0.15;
const CX = (MGR.x0 + MGR.x1) / 2;
const CZ = (MGR.z0 + MGR.z1) / 2;

// mesh name in the .glb -> clickable id + label
const OBJECTS: Record<
  string,
  {
    id: string;
    label?: { text: string; dot: string; at: [number, number, number] };
  }
> = {
  obj_plan: {
    id: "plan",
    label: { text: "Plan", dot: "#e0523f", at: [0.05, 3.05, WALL_Z + 0.2] },
  },
  obj_notice: {
    id: "notice",
    label: { text: "Notice", dot: "#f2a93b", at: [-3.75, 2.8, WALL_Z + 0.2] },
  },
  obj_meeting: { id: "meeting" },
  obj_desk: {
    id: "desk",
    label: { text: "Build", dot: "#3d6bff", at: [0.9, 2.0, 0.9] },
  },
  obj_vault: {
    id: "vault",
    label: { text: "Vault", dot: "#2e9d5b", at: [4.6, 1.85, -4.62] },
  },
  obj_manager: {
    id: "manager",
    label: { text: "Manager", dot: "#2f3a4a", at: [CX, 2.6, CZ - 0.8] },
  },
};

export function OfficeModel({
  side,
  onSelect,
}: {
  side: "left" | "right";
  onSelect: (id: string) => void;
}) {
  const { scene } = useGLTF(URL);
  const gl = useThree((s) => s.gl);
  const [hot, setHot] = useState<string | null>(null);
  const lockWiggle = useRef<() => void>(() => {});

  // swap the exported PBR materials for unlit ones that just show the baked texture
  const meshes = useMemo(() => {
    const byName: Record<string, Mesh> = {};
    const maxAniso = gl.capabilities.getMaxAnisotropy();
    scene.traverse((o: Object3D) => {
      const m = o as Mesh;
      if (!m.isMesh) return;
      const src = m.material as MeshStandardMaterial;
      if (src.map) src.map.anisotropy = Math.min(8, maxAniso);
      // each clickable object gets its own material so hover can brighten only that one
      m.material = new MeshBasicMaterial({ map: src.map, toneMapped: false });
      byName[m.name] = m;
    });
    return byName;
  }, [scene, gl]);

  // dollhouse cut-away: hide the side walls that would stand between camera and room
  useEffect(() => {
    if (meshes.wall_left) meshes.wall_left.visible = side === "left";
    if (meshes.wall_right) meshes.wall_right.visible = side === "right";
    if (meshes.wall_mgr) meshes.wall_mgr.visible = side === "right";
  }, [side, meshes]);

  useEffect(() => {
    for (const [name, m] of Object.entries(meshes)) {
      const id = OBJECTS[name]?.id;
      (m.material as MeshBasicMaterial).color.setScalar(
        id && id === hot ? 1.12 : 1,
      );
    }
  }, [hot, meshes]);

  const idOf = (e: ThreeEvent<PointerEvent | MouseEvent>) =>
    OBJECTS[e.object.name]?.id;

  return (
    <group>
      {/* biome-ignore lint/a11y/noStaticElementInteractions: three.js object, not a DOM element */}
      <primitive
        object={scene}
        onPointerOver={(e: ThreeEvent<PointerEvent>) => {
          const id = idOf(e);
          if (!id) return;
          e.stopPropagation();
          setHot(id);
          document.body.style.cursor = "pointer";
        }}
        onPointerOut={(e: ThreeEvent<PointerEvent>) => {
          if (!idOf(e)) return;
          setHot(null);
          document.body.style.cursor = "";
        }}
        onClick={(e: ThreeEvent<MouseEvent>) => {
          const id = idOf(e);
          if (!id) return;
          e.stopPropagation();
          if (id === "meeting") lockWiggle.current();
          onSelect(id);
        }}
      />
      {Object.values(OBJECTS).map(
        (o) =>
          o.label && (
            <Label
              key={o.id}
              at={o.label.at}
              text={o.label.text}
              dot={o.label.dot}
              hot={hot === o.id}
            />
          ),
      )}
      <Boards />
      <DoorExtras wiggle={lockWiggle} />
      <Screens />
      <Windows side={side} />
      <GlassPanes />
    </group>
  );
}

function Boards() {
  const plan = useMemo(() => canvasTexture(1100, 600, drawPlanBoard), []);
  const notice = useMemo(() => canvasTexture(520, 470, drawNoticeBoard), []);
  return (
    <>
      <mesh position={[-0.55, 1.8, WALL_Z + 0.082]}>
        <planeGeometry args={[3.26, 1.81]} />
        <meshBasicMaterial map={plan} toneMapped={false} />
      </mesh>
      <mesh position={[-3.75, 1.85, WALL_Z + 0.082]}>
        <planeGeometry args={[1.61, 1.46]} />
        <meshBasicMaterial map={notice} toneMapped={false} />
      </mesh>
    </>
  );
}

/** Door sign text, the red "locked" light and the padlock (which wiggles when the door is clicked). */
function DoorExtras({ wiggle }: { wiggle: React.RefObject<() => void> }) {
  const sign = useMemo(() => canvasTexture(512, 110, drawDoorSign), []);
  const lock = useRef<Group>(null);
  const start = useRef<number | null>(null);
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => {
    wiggle.current = () => {
      start.current = -1;
      invalidate();
    };
  }, [wiggle, invalidate]);
  useFrame(({ clock }) => {
    if (!lock.current || start.current === null) return;
    if (start.current < 0) start.current = clock.elapsedTime;
    const t = clock.elapsedTime - start.current;
    if (t < 0.6) {
      lock.current.rotation.z = Math.sin(t * 40) * 0.3 * (0.6 - t);
      invalidate();
    } else {
      lock.current.rotation.z = 0;
      start.current = null;
    }
  });
  return (
    <group position={[3.3, 0, WALL_Z]}>
      <mesh position={[0, 2.78, 0.063]}>
        <planeGeometry args={[1.36, 0.28]} />
        <meshBasicMaterial map={sign} toneMapped={false} />
      </mesh>
      <mesh position={[0.6, 2.38, 0.16]}>
        <sphereGeometry args={[0.035, 10, 10]} />
        <meshBasicMaterial color="#ff4a3d" toneMapped={false} />
      </mesh>
      <group ref={lock} position={[0.46, 0.92, 0.22]}>
        <RoundedBox args={[0.2, 0.17, 0.07]} radius={0.025} smoothness={2}>
          <meshStandardMaterial
            color="#c99a3a"
            roughness={0.35}
            metalness={0.6}
          />
        </RoundedBox>
        <mesh position={[0, 0.09, 0]}>
          <torusGeometry args={[0.065, 0.018, 8, 16, Math.PI]} />
          <meshStandardMaterial
            color="#8e959e"
            roughness={0.3}
            metalness={0.7}
          />
        </mesh>
      </group>
    </group>
  );
}

/** The four monitor screens on the shared desk. */
function Screens() {
  const screen = useMemo(() => canvasTexture(512, 320, drawScreen), []);
  const seats: [number, 1 | -1][] = [
    [-0.95, 1],
    [0.95, 1],
    [-0.95, -1],
    [0.95, -1],
  ];
  return (
    <group position={[0.9, 0, 0.9]}>
      {seats.map(([x, s]) => (
        <group
          key={`${x}${s}`}
          position={[x, 0.81, s * 0.38]}
          rotation={[0, s === 1 ? 0 : Math.PI, 0]}
        >
          <mesh position={[0, 0.46, -0.12 + 0.0195]}>
            <planeGeometry args={[0.74, 0.42]} />
            <meshBasicMaterial map={screen} toneMapped={false} />
          </mesh>
        </group>
      ))}
    </group>
  );
}

function Windows({ side }: { side: "left" | "right" }) {
  const sky = useMemo(() => canvasTexture(256, 160, drawWindow), []);
  const w =
    side === "left"
      ? { x: -H + T + 0.02, z: 1.2, r: Math.PI / 2 }
      : { x: H - T - 0.02, z: 2.2, r: -Math.PI / 2 };
  return (
    <group position={[w.x, 1.85, w.z]} rotation={[0, w.r, 0]}>
      <mesh position={[0, 0, 0.042]}>
        <planeGeometry args={[2.1, 1.25]} />
        <meshBasicMaterial map={sky} toneMapped={false} />
      </mesh>
    </group>
  );
}

/** Two glass walls of the manager room: plain transparency, no refraction (cheap). */
function GlassPanes() {
  const panes: { key: string; a: [number, number]; b: [number, number] }[] = [
    { key: "between", a: [H, MGR.z1], b: [H, MGR.z0 + T] },
    { key: "front", a: [MGR.x0, MGR.z1], b: [MGR.x1, MGR.z1] },
  ];
  return (
    <>
      {panes.map(({ key, a, b }) => {
        const len = Math.hypot(b[0] - a[0], b[1] - a[1]);
        const rot = -Math.atan2(b[1] - a[1], b[0] - a[0]);
        return (
          <mesh
            key={key}
            position={[(a[0] + b[0]) / 2, WALL_H / 2, (a[1] + b[1]) / 2]}
            rotation={[0, rot, 0]}
            renderOrder={2}
          >
            <planeGeometry args={[len, WALL_H]} />
            <meshBasicMaterial
              color="#cfe3ef"
              transparent
              opacity={0.18}
              depthWrite={false}
              side={2}
              toneMapped={false}
            />
          </mesh>
        );
      })}
    </>
  );
}

useGLTF.preload(URL);

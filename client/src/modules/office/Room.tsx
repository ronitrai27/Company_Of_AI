"use client";

// Blockout of the main office, made of simple rounded shapes.
// This fixes layout, camera and colours; the final look will be one baked, merged .glb from Blender.
import { RoundedBox } from "@react-three/drei";
import { type ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import {
  createContext,
  type ReactNode,
  useContext,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  type Group,
  type InstancedMesh,
  Object3D,
  Color as TColor,
} from "three";
import { Label } from "./Label";
import { usePlan } from "./plan";
import {
  canvasTexture,
  drawDoorSign,
  drawNoticeBoard,
  drawPlanBoard,
  drawScreen,
  drawWindow,
} from "./textures";

// ---------- palette (soft clay) ----------
export const C = {
  floor: "#efe8df",
  floorEdge: "#e2d9cd",
  wall: "#f7f4ef",
  wood: "#d8b48c",
  woodDark: "#b98a62",
  white: "#fbfaf8",
  metal: "#cfd4da",
  metalDark: "#aab1ba",
  ink: "#2f3a4a",
  leaf: "#6fae6a",
  leafDark: "#4f8f55",
  pot: "#ebe5dc",
  rug: "#e6ddd0",
  cushion: "#ece6dd",
  brass: "#e0b44c",
};

// ---------- hover highlight ----------
const Hot = createContext(false);

/** Material that brightens a little when its parent object is hovered. */
export function Mat({
  color,
  rough = 0.85,
  metal = 0,
}: {
  color: string;
  rough?: number;
  metal?: number;
}) {
  const hot = useContext(Hot);
  return (
    <meshStandardMaterial
      color={color}
      roughness={rough}
      metalness={metal}
      emissive="#ffffff"
      emissiveIntensity={hot ? 0.14 : 0}
    />
  );
}

type ObjectProps = {
  id: string;
  label?: { text: string; dot: string; at: [number, number, number] };
  onSelect?: (id: string) => void;
  children: ReactNode;
  position?: [number, number, number];
  rotation?: [number, number, number];
};

/** An object you can hover and click; shows an HTML chip label (not 3D text). */
function Interactive({
  id,
  label,
  onSelect,
  children,
  position,
  rotation,
}: ObjectProps) {
  const [hot, setHot] = useState(false);
  const over = (e: ThreeEvent<PointerEvent>) => {
    e.stopPropagation();
    setHot(true);
    document.body.style.cursor = "pointer";
  };
  const out = () => {
    setHot(false);
    document.body.style.cursor = "";
  };
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: three.js group, not a DOM element
    <group
      position={position}
      rotation={rotation}
      onPointerOver={over}
      onPointerOut={out}
      onClick={(e) => {
        e.stopPropagation();
        onSelect?.(id);
      }}
    >
      <Hot.Provider value={hot}>{children}</Hot.Provider>
      {label && (
        <Label at={label.at} text={label.text} dot={label.dot} hot={hot} />
      )}
    </group>
  );
}

// ---------- shell ----------
const FLOOR = 10.4;
const WALL_H = 3.2;
const WALL_T = 0.3;

// Floor plan: the main square + one box attached on the right-back: the manager's room.
// The two walls between them are glass, so the manager room is visible from both angles.
export const MGR = {
  x0: FLOOR / 2,
  x1: FLOOR / 2 + 4.2,
  z0: -FLOOR / 2,
  z1: -FLOOR / 2 + 4.3,
};
const GLASS = "#d6e6f0";
const FRAME = "#2b2f36";

/** A straight glass wall with thin dark frames, from (x0,z0) to (x1,z1). Plain transparency, no costly refraction. */
function GlassWall({
  a,
  b,
  doorAt,
}: {
  a: [number, number];
  b: [number, number];
  doorAt?: number; // 0..1 along the wall
}) {
  const dx = b[0] - a[0];
  const dz = b[1] - a[1];
  const len = Math.hypot(dx, dz);
  const rot = -Math.atan2(dz, dx);
  const posts = Math.max(2, Math.round(len / 1.4) + 1);
  return (
    <group
      position={[(a[0] + b[0]) / 2, 0, (a[1] + b[1]) / 2]}
      rotation={[0, rot, 0]}
    >
      <mesh position={[0, WALL_H / 2, 0]} renderOrder={2}>
        <boxGeometry args={[len, WALL_H, 0.04]} />
        <meshStandardMaterial
          color={GLASS}
          transparent
          opacity={0.22}
          roughness={0.1}
          depthWrite={false}
        />
      </mesh>
      {/* top + bottom rails */}
      {[0.03, WALL_H - 0.03].map((y) => (
        <mesh key={y} position={[0, y, 0]}>
          <boxGeometry args={[len, 0.06, 0.07]} />
          <Mat color={FRAME} rough={0.5} />
        </mesh>
      ))}
      {/* posts */}
      {Array.from({ length: posts }, (_, i) => (
        <mesh
          key={(i / posts).toFixed(3)}
          position={[-len / 2 + (i * len) / (posts - 1), WALL_H / 2, 0]}
        >
          <boxGeometry args={[0.06, WALL_H, 0.07]} />
          <Mat color={FRAME} rough={0.5} />
        </mesh>
      ))}
      {/* glass door: frame + vertical handle */}
      {doorAt !== undefined && (
        <group position={[-len / 2 + doorAt * len, 0, 0]}>
          {[-0.5, 0.5].map((x) => (
            <mesh key={x} position={[x, 1.1, 0]}>
              <boxGeometry args={[0.05, 2.2, 0.08]} />
              <Mat color={FRAME} rough={0.5} />
            </mesh>
          ))}
          <mesh position={[0, 2.2, 0]}>
            <boxGeometry args={[1.05, 0.05, 0.08]} />
            <Mat color={FRAME} rough={0.5} />
          </mesh>
          <mesh position={[0.35, 1.05, 0.06]}>
            <boxGeometry args={[0.03, 0.6, 0.03]} />
            <Mat color={C.metal} rough={0.3} metal={0.6} />
          </mesh>
        </group>
      )}
    </group>
  );
}

function Wall({ a, b }: { a: [number, number]; b: [number, number] }) {
  const lenX = Math.abs(b[0] - a[0]);
  const lenZ = Math.abs(b[1] - a[1]);
  return (
    <RoundedBox
      args={[Math.max(lenX, WALL_T), WALL_H, Math.max(lenZ, WALL_T)]}
      radius={0.08}
      smoothness={2}
      position={[(a[0] + b[0]) / 2, WALL_H / 2, (a[1] + b[1]) / 2]}
    >
      <Mat color={C.wall} />
    </RoundedBox>
  );
}

function SideWindow({
  x,
  z,
  facing,
}: {
  x: number;
  z: number;
  facing: 1 | -1;
}) {
  const windowTex = useMemo(() => canvasTexture(256, 160, drawWindow), []);
  return (
    <group position={[x, 1.85, z]} rotation={[0, (facing * Math.PI) / 2, 0]}>
      <RoundedBox args={[2.3, 1.45, 0.08]} radius={0.04} smoothness={2}>
        <Mat color={C.white} />
      </RoundedBox>
      <mesh position={[0, 0, 0.045]}>
        <planeGeometry args={[2.1, 1.25]} />
        <meshBasicMaterial map={windowTex} toneMapped={false} />
      </mesh>
      <mesh position={[0, 0, 0.05]}>
        <boxGeometry args={[0.05, 1.25, 0.02]} />
        <Mat color={C.white} />
      </mesh>
    </group>
  );
}

/**
 * Walls facing the camera are left out (dollhouse cut-away):
 *  angle 1 (camera front-right): back walls + left wall
 *  angle 2 (camera front-left):  back walls + right walls
 * Glass walls are always shown.
 */
function Shell({ side }: { side: "left" | "right" }) {
  const h = FLOOR / 2;
  const t = WALL_T / 2;
  return (
    <group>
      {/* floor: main square + manager box (overlapping a little so there is no seam) */}
      <RoundedBox
        args={[FLOOR, 0.4, FLOOR]}
        radius={0.12}
        smoothness={3}
        position={[0, -0.2, 0]}
      >
        <Mat color={C.floor} />
      </RoundedBox>
      <RoundedBox
        args={[MGR.x1 - MGR.x0 + 0.4, 0.4, MGR.z1 - MGR.z0]}
        radius={0.12}
        smoothness={3}
        position={[(MGR.x0 + MGR.x1) / 2 - 0.2, -0.2, (MGR.z0 + MGR.z1) / 2]}
      >
        <Mat color="#ece6de" />
      </RoundedBox>

      {/* back wall, running behind both rooms */}
      <Wall a={[-h - t, -h]} b={[MGR.x1 + t, -h]} />

      {side === "left" ? (
        <>
          <Wall a={[-h, -h - t]} b={[-h, h + t]} />
          <SideWindow x={-h + t + 0.02} z={1.2} facing={1} />
        </>
      ) : (
        <>
          {/* main room right wall, only the part in front of the manager room */}
          <Wall a={[h, MGR.z1]} b={[h, h + t]} />
          <SideWindow x={h - t - 0.02} z={2.2} facing={-1} />
          {/* manager room outer wall */}
          <Wall a={[MGR.x1, -h - t]} b={[MGR.x1, MGR.z1 + t]} />
        </>
      )}

      {/* glass: between the rooms (with the door) and the manager room's front */}
      <GlassWall a={[h, MGR.z1]} b={[h, MGR.z0 + t]} doorAt={0.25} />
      <GlassWall a={[MGR.x0, MGR.z1]} b={[MGR.x1, MGR.z1]} />
    </group>
  );
}

// ---------- back wall items ----------
const WALL_Z = -FLOOR / 2 + WALL_T + 0.02 - 0.15;

function PlanBoard({ onSelect }: { onSelect: (id: string) => void }) {
  const tex = useMemo(
    () => canvasTexture(1100, 600, drawPlanBoard(usePlan.getState().plan)),
    [],
  );
  return (
    <Interactive
      id="plan"
      onSelect={onSelect}
      position={[-0.55, 1.8, WALL_Z]}
      label={{ text: "Plan", dot: "#e0523f", at: [0.6, 1.25, 0.2] }}
    >
      <RoundedBox
        args={[3.4, 1.95, 0.08]}
        radius={0.04}
        smoothness={2}
        position={[0, 0, 0.04]}
      >
        <Mat color="#dfe3e8" rough={0.5} />
      </RoundedBox>
      <mesh position={[0, 0, 0.085]}>
        <planeGeometry args={[3.24, 1.79]} />
        <meshStandardMaterial map={tex} roughness={0.6} />
      </mesh>
      {/* marker tray */}
      <RoundedBox
        args={[1.3, 0.05, 0.14]}
        radius={0.02}
        smoothness={2}
        position={[0.6, -1.02, 0.1]}
      >
        <Mat color="#dfe3e8" />
      </RoundedBox>
      {["#e0523f", "#3d5bd9", "#2f3a4a"].map((c, i) => (
        <mesh
          key={c}
          position={[0.25 + i * 0.25, -0.98, 0.12]}
          rotation={[0, 0, Math.PI / 2]}
        >
          <cylinderGeometry args={[0.025, 0.025, 0.2, 8]} />
          <Mat color={c} />
        </mesh>
      ))}
    </Interactive>
  );
}

function NoticeBoard({ onSelect }: { onSelect: (id: string) => void }) {
  const tex = useMemo(() => canvasTexture(520, 470, drawNoticeBoard), []);
  return (
    <Interactive
      id="notice"
      onSelect={onSelect}
      position={[-3.75, 1.85, WALL_Z]}
      label={{ text: "Notice", dot: "#f2a93b", at: [0, 0.95, 0.2] }}
    >
      <RoundedBox
        args={[1.75, 1.6, 0.08]}
        radius={0.04}
        smoothness={2}
        position={[0, 0, 0.04]}
      >
        <Mat color={C.woodDark} />
      </RoundedBox>
      <mesh position={[0, 0, 0.085]}>
        <planeGeometry args={[1.6, 1.45]} />
        <meshStandardMaterial map={tex} roughness={0.9} />
      </mesh>
    </Interactive>
  );
}

/** The single locked door. Click it: the padlock wiggles. */
function MeetingDoor({ onSelect }: { onSelect: (id: string) => void }) {
  const sign = useMemo(() => canvasTexture(512, 110, drawDoorSign), []);
  const lock = useRef<Group>(null);
  const start = useRef<number | null>(null); // -1 = start on next frame
  const invalidate = useThree((s) => s.invalidate);
  useFrame(({ clock }) => {
    if (!lock.current || start.current === null) return;
    if (start.current < 0) start.current = clock.elapsedTime;
    const t = clock.elapsedTime - start.current;
    if (t < 0.6) {
      lock.current.rotation.z = Math.sin(t * 40) * 0.3 * (0.6 - t);
      invalidate(); // keep frames coming only while it moves
    } else {
      lock.current.rotation.z = 0;
      start.current = null;
    }
  });
  return (
    <Interactive
      id="meeting"
      position={[3.3, 0, WALL_Z]}
      onSelect={(id) => {
        start.current = -1;
        invalidate();
        onSelect(id);
      }}
    >
      {/* frame + door */}
      <RoundedBox
        args={[1.5, 2.5, 0.1]}
        radius={0.04}
        smoothness={2}
        position={[0, 1.25, 0.05]}
      >
        <Mat color={C.woodDark} />
      </RoundedBox>
      <RoundedBox
        args={[1.28, 2.34, 0.08]}
        radius={0.04}
        smoothness={2}
        position={[0, 1.17, 0.11]}
      >
        <Mat color={C.wood} />
      </RoundedBox>
      {/* door panels */}
      {[1.7, 0.65].map((y) => (
        <RoundedBox
          key={y}
          args={[0.95, 0.75, 0.02]}
          radius={0.02}
          smoothness={2}
          position={[0, y, 0.16]}
        >
          <Mat color="#cfa77c" />
        </RoundedBox>
      ))}
      {/* handle */}
      <mesh position={[0.46, 1.15, 0.2]}>
        <sphereGeometry args={[0.05, 12, 12]} />
        <Mat color={C.brass} rough={0.35} metal={0.6} />
      </mesh>
      {/* padlock */}
      <group ref={lock} position={[0.46, 0.92, 0.22]}>
        <RoundedBox args={[0.2, 0.17, 0.07]} radius={0.025} smoothness={2}>
          <Mat color={C.brass} rough={0.35} metal={0.6} />
        </RoundedBox>
        <mesh position={[0, 0.09, 0]}>
          <torusGeometry args={[0.065, 0.018, 8, 16, Math.PI]} />
          <Mat color={C.metalDark} rough={0.3} metal={0.7} />
        </mesh>
      </group>
      {/* red "locked" light */}
      <mesh position={[0.6, 2.38, 0.12]}>
        <sphereGeometry args={[0.035, 10, 10]} />
        <meshBasicMaterial color="#ff4a3d" toneMapped={false} />
      </mesh>
      {/* sign */}
      <RoundedBox
        args={[1.42, 0.32, 0.04]}
        radius={0.03}
        smoothness={2}
        position={[0, 2.78, 0.04]}
      >
        <Mat color={C.ink} />
      </RoundedBox>
      <mesh position={[0, 2.78, 0.065]}>
        <planeGeometry args={[1.36, 0.28]} />
        <meshBasicMaterial map={sign} toneMapped={false} />
      </mesh>
    </Interactive>
  );
}

// ---------- floor items ----------
/** Big shared white desk for 4: two monitors per side, a low divider, drawer pedestals. */
function BenchDesk({ onSelect }: { onSelect: (id: string) => void }) {
  const screen = useMemo(() => canvasTexture(512, 320, drawScreen), []);
  const W = 3.8;
  const D = 1.7;
  const seats: [number, 1 | -1][] = [
    [-0.95, 1],
    [0.95, 1],
    [-0.95, -1],
    [0.95, -1],
  ];
  return (
    <Interactive
      id="desk"
      onSelect={onSelect}
      position={[0.9, 0, 0.9]}
      label={{ text: "Build", dot: "#3d6bff", at: [0, 2.0, 0] }}
    >
      {/* top */}
      <RoundedBox
        args={[W, 0.08, D]}
        radius={0.03}
        smoothness={2}
        position={[0, 0.78, 0]}
      >
        <Mat color={C.white} />
      </RoundedBox>
      {/* end legs */}
      {[-W / 2 + 0.06, W / 2 - 0.06].map((x) => (
        <RoundedBox
          key={x}
          args={[0.08, 0.74, D - 0.1]}
          radius={0.03}
          smoothness={2}
          position={[x, 0.37, 0]}
        >
          <Mat color={C.white} />
        </RoundedBox>
      ))}
      {/* drawer pedestals in the middle */}
      {[-1, 1].map((d) => (
        <RoundedBox
          key={d}
          args={[0.45, 0.62, 0.7]}
          radius={0.03}
          smoothness={2}
          position={[0, 0.33, d * 0.42]}
        >
          <Mat color="#f1efeb" />
        </RoundedBox>
      ))}
      {/* low divider down the middle, soft sage like the reference */}
      <RoundedBox
        args={[W - 0.3, 0.36, 0.04]}
        radius={0.015}
        smoothness={2}
        position={[0, 1.0, 0]}
      >
        <meshStandardMaterial
          color="#cfdccb"
          roughness={0.6}
          transparent
          opacity={0.85}
        />
      </RoundedBox>
      {seats.map(([x, side]) => (
        <group
          key={`${x}${side}`}
          position={[x, 0.82, side * 0.38]}
          rotation={[0, side === 1 ? 0 : Math.PI, 0]}
        >
          {/* monitor faces the person sitting on this side */}
          <group position={[0, 0, -0.12]}>
            <mesh position={[0, 0.12, 0]}>
              <cylinderGeometry args={[0.03, 0.04, 0.24, 8]} />
              <Mat color={C.metalDark} />
            </mesh>
            <RoundedBox
              args={[0.8, 0.48, 0.04]}
              radius={0.02}
              smoothness={2}
              position={[0, 0.46, 0]}
            >
              <Mat color={FRAME} rough={0.4} />
            </RoundedBox>
            <mesh position={[0, 0.46, 0.022]}>
              <planeGeometry args={[0.74, 0.42]} />
              <meshBasicMaterial map={screen} toneMapped={false} />
            </mesh>
          </group>
          <RoundedBox
            args={[0.5, 0.02, 0.16]}
            radius={0.01}
            smoothness={2}
            position={[0, 0.01, 0.2]}
          >
            <Mat color="#3a3f47" />
          </RoundedBox>
        </group>
      ))}
      {/* a few small things on the desk */}
      <Plant position={[-W / 2 + 0.25, 0.82, 0.45]} scale={0.3} />
      <Plant position={[W / 2 - 0.25, 0.82, -0.45]} scale={0.3} />
      {/* chairs */}
      {seats.map(([x, side]) => (
        <OfficeChair
          key={`c${x}${side}`}
          position={[x, 0, side * 1.25]}
          rotation={side === 1 ? Math.PI : 0}
        />
      ))}
    </Interactive>
  );
}

/** Black task chair with a 5-star base (simplified). */
function OfficeChair({
  position,
  rotation = 0,
  tall = false,
}: {
  position: [number, number, number];
  rotation?: number;
  tall?: boolean;
}) {
  const black = "#2f3238";
  return (
    <group position={position} rotation={[0, rotation, 0]}>
      <RoundedBox
        args={[0.55, 0.1, 0.52]}
        radius={0.04}
        smoothness={2}
        position={[0, 0.48, 0]}
      >
        <Mat color={black} rough={0.7} />
      </RoundedBox>
      <RoundedBox
        args={[0.52, tall ? 0.85 : 0.6, 0.08]}
        radius={0.04}
        smoothness={2}
        position={[0, tall ? 0.98 : 0.86, -0.25]}
        rotation={[-0.1, 0, 0]}
      >
        <Mat color={black} rough={0.7} />
      </RoundedBox>
      <mesh position={[0, 0.26, 0]}>
        <cylinderGeometry args={[0.03, 0.03, 0.42, 8]} />
        <Mat color={C.metalDark} rough={0.3} metal={0.6} />
      </mesh>
      {[0, 1, 2, 3, 4].map((i) => (
        <mesh
          key={i}
          position={[0, 0.05, 0]}
          rotation={[0, (i * Math.PI * 2) / 5, 0]}
        >
          <boxGeometry args={[0.05, 0.04, 0.6]} />
          <Mat color={black} rough={0.7} />
        </mesh>
      ))}
    </group>
  );
}

/** The manager's room, behind glass. */
function ManagerRoom({ onSelect }: { onSelect: (id: string) => void }) {
  const cx = (MGR.x0 + MGR.x1) / 2;
  const cz = (MGR.z0 + MGR.z1) / 2;
  return (
    <Interactive
      id="manager"
      onSelect={onSelect}
      position={[cx, 0, cz]}
      label={{ text: "Manager", dot: "#2f3a4a", at: [0, 2.6, -0.8] }}
    >
      {/* desk facing the glass front */}
      <group position={[0.1, 0, 0.1]}>
        <RoundedBox
          args={[1.9, 0.07, 0.9]}
          radius={0.03}
          smoothness={2}
          position={[0, 0.76, 0]}
        >
          <Mat color={C.white} />
        </RoundedBox>
        {[-0.88, 0.88].map((x) => (
          <RoundedBox
            key={x}
            args={[0.06, 0.74, 0.8]}
            radius={0.02}
            smoothness={2}
            position={[x, 0.37, 0]}
          >
            <Mat color={C.white} />
          </RoundedBox>
        ))}
        {/* laptop, open */}
        <group position={[0, 0.8, 0.05]} rotation={[0, Math.PI, 0]}>
          <RoundedBox args={[0.5, 0.02, 0.34]} radius={0.01} smoothness={2}>
            <Mat color={C.metal} />
          </RoundedBox>
          <RoundedBox
            args={[0.5, 0.32, 0.02]}
            radius={0.01}
            smoothness={2}
            position={[0, 0.16, -0.17]}
            rotation={[-0.25, 0, 0]}
          >
            <Mat color={C.metal} />
          </RoundedBox>
        </group>
        <Plant position={[0.75, 0.79, -0.2]} scale={0.28} />
        <OfficeChair position={[0, 0, -0.85]} tall />
      </group>
      {/* side cabinet + framed picture on the back wall */}
      <RoundedBox
        args={[0.9, 0.75, 0.45]}
        radius={0.03}
        smoothness={2}
        position={[1.45, 0.375, -1.7]}
      >
        <Mat color="#f1efeb" />
      </RoundedBox>
      <Plant position={[1.45, 0.75, -1.7]} scale={0.35} />
      <group position={[-0.6, 1.9, -FLOOR / 2 + WALL_T / 2 + 0.03 - cz]}>
        <RoundedBox args={[1.0, 0.75, 0.04]} radius={0.02} smoothness={2}>
          <Mat color={FRAME} />
        </RoundedBox>
        <mesh position={[0, 0, 0.022]}>
          <planeGeometry args={[0.88, 0.63]} />
          <meshStandardMaterial color="#e9eef2" roughness={0.9} />
        </mesh>
        {/* simple mountain print */}
        <mesh position={[0, -0.08, 0.025]}>
          <circleGeometry args={[0.26, 3]} />
          <meshStandardMaterial color="#9aa6b2" roughness={0.9} />
        </mesh>
      </group>
      <Plant position={[-1.6, 0, -1.65]} scale={0.95} />
    </Interactive>
  );
}

function RoundTable() {
  return (
    <group position={[-2.55, 0, 1.9]}>
      <mesh position={[0, 0.006, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[1.75, 40]} />
        <Mat color={C.rug} rough={1} />
      </mesh>
      <mesh position={[0, 0.74, 0]}>
        <cylinderGeometry args={[0.85, 0.85, 0.07, 36]} />
        <Mat color={C.wood} />
      </mesh>
      <mesh position={[0, 0.37, 0]}>
        <cylinderGeometry args={[0.07, 0.09, 0.7, 10]} />
        <Mat color={C.white} />
      </mesh>
      <mesh position={[0, 0.03, 0]}>
        <cylinderGeometry args={[0.42, 0.45, 0.05, 24]} />
        <Mat color={C.white} />
      </mesh>
      {/* laptop + notebook */}
      <group position={[0.15, 0.78, 0.1]} rotation={[0, -0.6, 0]}>
        <RoundedBox args={[0.5, 0.02, 0.34]} radius={0.01} smoothness={2}>
          <Mat color={C.metal} />
        </RoundedBox>
        <RoundedBox
          args={[0.5, 0.32, 0.02]}
          radius={0.01}
          smoothness={2}
          position={[0, 0.16, -0.17]}
          rotation={[-0.25, 0, 0]}
        >
          <Mat color={C.metal} />
        </RoundedBox>
      </group>
      <mesh position={[-0.35, 0.78, -0.2]} rotation={[-Math.PI / 2, 0, 0.4]}>
        <planeGeometry args={[0.3, 0.38]} />
        <Mat color="#fff7e0" />
      </mesh>
      {[0.6, 2.6, 4.4].map((a) => (
        <Stool key={a} angle={a} />
      ))}
    </group>
  );
}

function Stool({ angle }: { angle: number }) {
  const r = 1.2;
  return (
    <group position={[Math.sin(angle) * r, 0, Math.cos(angle) * r]}>
      <mesh position={[0, 0.46, 0]}>
        <cylinderGeometry args={[0.26, 0.24, 0.1, 20]} />
        <Mat color={C.cushion} />
      </mesh>
      <mesh position={[0, 0.22, 0]}>
        <cylinderGeometry args={[0.035, 0.035, 0.42, 8]} />
        <Mat color={C.woodDark} />
      </mesh>
    </group>
  );
}

const BOOK_COLORS = [
  "#e07a4f",
  "#3d5bd9",
  "#f2c14e",
  "#6fae6a",
  "#a99be6",
  "#efe6d8",
  "#2f3a4a",
];

/** Books are one instanced mesh: 18 books = 1 draw call. */
function Bookshelf() {
  const books = useRef<InstancedMesh>(null);

  const N = 18;
  useLayoutEffect(() => {
    const m = books.current;
    if (!m) return;
    const o = new Object3D();
    const col = new TColor();
    for (let i = 0; i < N; i++) {
      const shelf = Math.floor(i / 6);
      const k = i % 6;
      const h = 0.28 + ((i * 7) % 5) * 0.03;
      o.position.set(
        0,
        0.12 + shelf * 0.5 + h / 2,
        -0.8 + k * 0.2 + (shelf % 2) * 0.12,
      );
      o.rotation.set(k === 5 ? 0.25 : 0, 0, 0);
      o.scale.set(1, h / 0.3, 1);
      o.updateMatrix();
      m.setMatrixAt(i, o.matrix);
      m.setColorAt(i, col.set(BOOK_COLORS[(i * 3) % BOOK_COLORS.length]));
    }
    m.instanceMatrix.needsUpdate = true;
    if (m.instanceColor) m.instanceColor.needsUpdate = true;
  }, []);
  return (
    <group position={[-4.55, 0, -1.6]}>
      {/* shelves */}
      {[0.06, 0.56, 1.06, 1.56].map((y) => (
        <RoundedBox
          key={y}
          args={[0.55, 0.06, 2.2]}
          radius={0.02}
          smoothness={2}
          position={[0, y, 0]}
        >
          <Mat color={C.white} />
        </RoundedBox>
      ))}
      {[-1.07, 1.07].map((z) => (
        <RoundedBox
          key={z}
          args={[0.55, 1.6, 0.06]}
          radius={0.02}
          smoothness={2}
          position={[0, 0.8, z]}
        >
          <Mat color={C.white} />
        </RoundedBox>
      ))}
      <instancedMesh ref={books} args={[undefined, undefined, N]}>
        <boxGeometry args={[0.32, 0.3, 0.12]} />
        <meshStandardMaterial roughness={0.8} />
      </instancedMesh>
      {/* a little vase on top */}
      <mesh position={[0, 1.72, 0.6]}>
        <sphereGeometry args={[0.12, 14, 14]} />
        <Mat color="#d9c7b0" />
      </mesh>
      <Plant position={[0, 1.6, -0.6]} scale={0.4} />
    </group>
  );
}

/** File storage: the Vault. */
function Vault({ onSelect }: { onSelect: (id: string) => void }) {
  return (
    <Interactive
      id="vault"
      onSelect={onSelect}
      position={[4.6, 0, -4.62]}
      rotation={[0, 0, 0]}
      label={{ text: "Vault", dot: "#2e9d5b", at: [0, 1.65, 0] }}
    >
      <RoundedBox
        args={[0.9, 1.35, 0.75]}
        radius={0.05}
        smoothness={2}
        position={[0, 0.675, 0]}
      >
        <Mat color={C.metal} rough={0.45} metal={0.25} />
      </RoundedBox>
      {[0.32, 0.72, 1.12].map((y) => (
        <group key={y} position={[0, y, 0.38]}>
          <RoundedBox args={[0.8, 0.36, 0.03]} radius={0.02} smoothness={2}>
            <Mat color="#dde1e6" rough={0.45} metal={0.2} />
          </RoundedBox>
          <RoundedBox
            args={[0.3, 0.05, 0.05]}
            radius={0.02}
            smoothness={2}
            position={[0, 0.06, 0.03]}
          >
            <Mat color={C.metalDark} rough={0.3} metal={0.6} />
          </RoundedBox>
          <mesh position={[0, -0.06, 0.017]}>
            <planeGeometry args={[0.2, 0.07]} />
            <Mat color="#ffffff" />
          </mesh>
        </group>
      ))}
      {/* folders on top */}
      {[0, 1, 2].map((i) => (
        <RoundedBox
          key={i}
          args={[0.08, 0.3, 0.42]}
          radius={0.01}
          smoothness={2}
          position={[-0.25 + i * 0.1, 1.5, 0]}
          rotation={[0, 0, i === 2 ? -0.3 : 0]}
        >
          <Mat color={["#3d5bd9", "#f2c14e", "#e07a4f"][i]} />
        </RoundedBox>
      ))}
    </Interactive>
  );
}

function WaterCooler() {
  return (
    <group position={[4.5, 0, 0.6]}>
      <RoundedBox
        args={[0.5, 1.0, 0.5]}
        radius={0.04}
        smoothness={2}
        position={[0, 0.5, 0]}
      >
        <Mat color={C.white} />
      </RoundedBox>
      <mesh position={[0, 1.25, 0]}>
        <cylinderGeometry args={[0.18, 0.2, 0.5, 18]} />
        <meshStandardMaterial
          color="#5b7fe0"
          roughness={0.2}
          transparent
          opacity={0.8}
        />
      </mesh>
      <mesh position={[0.1, 0.7, 0.26]}>
        <boxGeometry args={[0.06, 0.06, 0.04]} />
        <Mat color="#3d5bd9" />
      </mesh>
    </group>
  );
}

/** Leaves are one instanced mesh per plant. */
export function Plant({
  position,
  scale = 1,
}: {
  position: [number, number, number];
  scale?: number;
}) {
  const leaves = useRef<InstancedMesh>(null);
  const N = 7;
  useLayoutEffect(() => {
    const m = leaves.current;
    if (!m) return;
    const o = new Object3D();
    for (let i = 0; i < N; i++) {
      const a = (i / N) * Math.PI * 2;
      const tall = i === 0;
      o.position.set(
        tall ? 0 : Math.sin(a) * 0.22,
        tall ? 1.15 : 0.85 + (i % 3) * 0.12,
        tall ? 0 : Math.cos(a) * 0.22,
      );
      o.rotation.set(
        tall ? 0 : Math.cos(a) * 0.6,
        0,
        tall ? 0 : -Math.sin(a) * 0.6,
      );
      o.scale.set(0.16, tall ? 0.45 : 0.36, 0.08);
      o.updateMatrix();
      m.setMatrixAt(i, o.matrix);
    }
    m.instanceMatrix.needsUpdate = true;
  }, []);
  return (
    <group position={position} scale={scale}>
      <mesh position={[0, 0.25, 0]}>
        <cylinderGeometry args={[0.28, 0.22, 0.5, 18]} />
        <Mat color={C.pot} />
      </mesh>
      <mesh position={[0, 0.6, 0]}>
        <cylinderGeometry args={[0.025, 0.03, 0.4, 6]} />
        <Mat color={C.leafDark} />
      </mesh>
      <instancedMesh ref={leaves} args={[undefined, undefined, N]}>
        <sphereGeometry args={[1, 10, 8]} />
        <meshStandardMaterial color={C.leaf} roughness={0.9} />
      </instancedMesh>
    </group>
  );
}

// ---------- the room ----------
export function Room({
  side,
  onSelect,
}: {
  side: "left" | "right";
  onSelect: (id: string) => void;
}) {
  return (
    <group>
      <Shell side={side} />
      <NoticeBoard onSelect={onSelect} />
      <PlanBoard onSelect={onSelect} />
      <MeetingDoor onSelect={onSelect} />
      <BenchDesk onSelect={onSelect} />
      <ManagerRoom onSelect={onSelect} />
      <RoundTable />
      <Bookshelf />
      <Vault onSelect={onSelect} />
      <WaterCooler />
      <Plant position={[-4.25, 0, -4.25]} scale={1.25} />
      <Plant position={[2.05, 0, -4.3]} scale={0.9} />
      <Plant position={[4.4, 0, 4.4]} scale={1.0} />
    </group>
  );
}

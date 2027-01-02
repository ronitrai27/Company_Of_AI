"use client";

// The office as baked in Blender (infra/blender/build_decor.py -> public/models/decor/room.glb), without the
// things the user can change: those are in OfficeDecor.tsx.
// Lighting, soft shadows and textures are already painted into the model's textures, so every mesh uses
// MeshBasicMaterial: no lighting maths per frame. Live content (boards, screens, sign, padlock, glass)
// is drawn on top here, at the same coordinates as the Blender layout.
import { RoundedBox, useGLTF } from "@react-three/drei";
import { type ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import {
  useDeferredValue,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
} from "react";
import {
  type Group,
  type Mesh,
  type MeshBasicMaterial,
  PlaneGeometry,
} from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { useBoard } from "@/modules/board/store";
import { BoardBadges } from "./BoardBadges";
import { useBakedMeshes, useCutaway } from "./baked";
import { Clock } from "./Clock";
import { coverOf, modelOf, type SurfaceId } from "./decor";
import { useHover } from "./hover";
import { Label } from "./Label";
import { useLook } from "./look";
import { SkipBroken } from "./OfficeDecor";
import {
  canvasTexture,
  drawBoard,
  drawDoorSign,
  drawNoticeBoard,
  drawScreen,
  drawWindow,
} from "./textures";

const URL = "/models/decor/room.glb";
const LEFT_ONLY = ["wall_left"];
const RIGHT_ONLY = ["wall_mgr"];

// layout constants (must match build_office.py / Room.tsx)
const FLOOR = 10.4;
const WALL_H = 3.2;
const WALL_T = 0.3;
const H = FLOOR / 2;
const T = WALL_T / 2;
const MGR = { x0: H, x1: H + 4.2, z0: -H, z1: -H + 4.3 };
const PM = { x0: H, x1: MGR.x1, z0: MGR.z1, z1: H }; // product manager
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
    label: { text: "Plan", dot: "#e0523f", at: [0.85, 2.98, WALL_Z + 0.2] },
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
  obj_pm: {
    id: "pm",
    label: { text: "Product", dot: "#a99be6", at: [7.65, 1.95, 1.2] },
  },
  obj_manager: {
    id: "manager",
    label: { text: "Manager", dot: "#2f3a4a", at: [CX, 2.6, CZ - 0.8] },
  },
};

const idOf = (name: string) => OBJECTS[name]?.id;

export function OfficeModel({
  onSelect,
  onBoard,
  labels = true,
}: {
  onSelect: (id: string) => void;
  /** A badge of the whiteboard was clicked. It has to stay the same function between renders. */
  onBoard: (list: "open" | "done") => void;
  labels?: boolean;
}) {
  const { scene } = useGLTF(URL);
  const { hot, events, leave } = useHover(idOf);
  const lockWiggle = useRef<() => void>(() => {});

  const meshes = useBakedMeshes(scene);
  const winLeft = useRef<Group>(null);
  const winRight = useRef<Group>(null);
  // window panes follow their walls
  useCutaway(meshes, LEFT_ONLY, RIGHT_ONLY, [winLeft], [winRight]);

  useEffect(() => {
    for (const [name, m] of Object.entries(meshes)) {
      const id = OBJECTS[name]?.id;
      (m.material as MeshBasicMaterial).color.setScalar(
        id && id === hot ? 1.12 : 1,
      );
    }
  }, [hot, meshes]);

  return (
    <group>
      {/* biome-ignore lint/a11y/noStaticElementInteractions: three.js object, not a DOM element */}
      <primitive
        object={scene}
        {...events}
        onClick={(e: ThreeEvent<MouseEvent>) => {
          const id = idOf(e.object.name);
          if (!id) return;
          e.stopPropagation();
          leave();
          if (id === "meeting") lockWiggle.current();
          onSelect(id);
        }}
      />
      {Object.values(OBJECTS).map(
        (o) =>
          labels &&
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
      {labels && (
        <BoardBadges at={[-1.75, 2.74, WALL_Z + 0.1]} onOpen={onBoard} />
      )}
      <Cover surface="wall" room={meshes} />
      <Cover surface="floor" room={meshes} />
      <Boards />
      <DoorExtras wiggle={lockWiggle} />
      <Screens />
      <Windows left={winLeft} right={winRight} />
      <GlassPanes />
    </group>
  );
}

/** Other walls or another floor, if the user picked one. While it loads, the one from before stays. */
function Cover({
  surface,
  room,
}: {
  surface: SurfaceId;
  room: Record<string, Mesh>;
}) {
  const item = useDeferredValue(useLook((s) => coverOf(surface, s.placed)));
  if (item === "original") return null;
  return (
    <SkipBroken key={item}>
      <CoverModel url={modelOf(surface, item)} room={room} />
    </SkipBroken>
  );
}

/** Takes the place of the meshes of the room that have the same names. */
function CoverModel({
  url,
  room,
}: {
  url: string;
  room: Record<string, Mesh>;
}) {
  const { scene } = useGLTF(url);
  const meshes = useBakedMeshes(scene);
  const invalidate = useThree((s) => s.invalidate);
  useCutaway(meshes, LEFT_ONLY, RIGHT_ONLY);
  useLayoutEffect(() => {
    // the material, not the mesh: useCutaway shows and hides the meshes
    const show = (on: boolean) => {
      for (const name of Object.keys(meshes))
        if (room[name]) (room[name].material as MeshBasicMaterial).visible = on;
      invalidate();
    };
    show(false);
    return () => show(true);
  }, [meshes, room, invalidate]);
  return <primitive object={scene} />;
}

function Boards() {
  const { cards, unwritten } = useBoard();
  const plan = useMemo(() => {
    const onWall = cards?.filter((c) => !unwritten.includes(c.id));
    return canvasTexture(1100, 600, drawBoard(onWall ?? []));
  }, [cards, unwritten]);
  useEffect(() => () => plan.dispose(), [plan]); // free the old picture
  const notice = useMemo(() => canvasTexture(520, 470, drawNoticeBoard), []);
  return (
    <>
      <Clock position={[-0.55, 3.02, WALL_Z]} />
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
      {/* the product manager's computer */}
      <mesh position={[6.75, 1.27, 0.34]}>
        <planeGeometry args={[0.8, 0.46]} />
        <meshBasicMaterial map={screen} toneMapped={false} />
      </mesh>
    </group>
  );
}

function Windows({
  left,
  right,
}: {
  left: React.RefObject<Group | null>;
  right: React.RefObject<Group | null>;
}) {
  const sky = useMemo(() => canvasTexture(256, 160, drawWindow), []);
  const wins = [
    { ref: left, x: -H + T + 0.02, z: 1.2, r: Math.PI / 2 },
    { ref: right, x: PM.x1 - T - 0.02, z: 2.2, r: -Math.PI / 2 },
  ];
  return (
    <>
      {wins.map((w) => (
        <group
          key={w.x}
          ref={w.ref}
          position={[w.x, 1.85, w.z]}
          rotation={[0, w.r, 0]}
        >
          <mesh position={[0, 0, 0.042]}>
            <planeGeometry args={[2.1, 1.25]} />
            <meshBasicMaterial map={sky} toneMapped={false} />
          </mesh>
        </group>
      ))}
    </>
  );
}

/** The glass walls of the manager's and the product manager's room: [from, to] as [x, z]. */
const PANES: [[number, number], [number, number]][] = [
  [
    [H, PM.z1],
    [H, MGR.z0 + T],
  ], // between them and the shared office
  [
    [MGR.x0, MGR.z1],
    [MGR.x1, MGR.z1],
  ], // between the two rooms
  [
    [PM.x0, PM.z1],
    [PM.x1, PM.z1],
  ], // front
];

/** Plain transparency, no refraction (cheap), and all panes in one draw call. */
function GlassPanes() {
  const glass = useMemo(
    () =>
      mergeGeometries(
        PANES.map(([a, b]) =>
          new PlaneGeometry(Math.hypot(b[0] - a[0], b[1] - a[1]), WALL_H)
            .rotateY(-Math.atan2(b[1] - a[1], b[0] - a[0]))
            .translate((a[0] + b[0]) / 2, WALL_H / 2, (a[1] + b[1]) / 2),
        ),
      ),
    [],
  );
  return (
    <mesh geometry={glass} renderOrder={2}>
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
}

useGLTF.preload(URL);

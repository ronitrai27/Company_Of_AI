"use client";

// The meeting room as baked in Blender (infra/blender/build_meeting.py -> public/models/meeting.glb).
// A separate room from the main office. Live content (slide, agenda) is drawn on top at the same
// coordinates as the Blender layout.
import { useGLTF } from "@react-three/drei";
import type { ThreeEvent } from "@react-three/fiber";
import { useCallback, useMemo, useRef, useState } from "react";
import type { Group } from "three";
import { useBakedMeshes, useCutaway, useHoverTint } from "./baked";
import { Label } from "./Label";
import { canvasTexture, drawAgenda, drawSlide } from "./textures";

const URL = "/models/meeting.glb";

// layout constants (must match build_meeting.py)
const RW = 8.0;
const RD = 6.4;
const WALL_T = 0.3;
const T = WALL_T / 2;
const BACK_Z = -RD / 2 + T + 0.02;
const LEFT_X = -RW / 2 + T + 0.02;

const OBJECTS: Record<
  string,
  {
    id: string;
    label?: { text: string; dot: string; at: [number, number, number] };
  }
> = {
  obj_screen: {
    id: "screen",
    label: { text: "Screen", dot: "#8b5cf6", at: [-0.9, 3.25, BACK_Z + 0.3] },
  },
  obj_agenda: {
    id: "agenda",
    label: { text: "Agenda", dot: "#f2a93b", at: [LEFT_X + 0.3, 2.65, 0.2] },
  },
  obj_door: {
    id: "office",
    label: {
      text: "Back to office",
      dot: "#2e9d5b",
      at: [2.9, 2.75, BACK_Z + 0.3],
    },
  },
  obj_table: {
    id: "table",
    label: { text: "Team table", dot: "#3d6bff", at: [0, 1.7, 0.35] },
  },
};
const LEFT_ONLY = ["wall_left", "obj_agenda"]; // the agenda board hangs on the left wall
const RIGHT_ONLY = ["wall_right"];

export function MeetingModel({ onSelect }: { onSelect: (id: string) => void }) {
  const { scene } = useGLTF(URL);
  const meshes = useBakedMeshes(scene);
  const [hot, setHot] = useState<string | null>(null);
  const idOfName = useCallback((name: string) => OBJECTS[name]?.id, []);
  const agendaRef = useRef<Group>(null);
  useCutaway(meshes, 0, LEFT_ONLY, RIGHT_ONLY, [agendaRef]); // agenda text belongs to the left wall
  useHoverTint(meshes, idOfName, hot);
  const idOf = (e: ThreeEvent<PointerEvent | MouseEvent>) =>
    OBJECTS[e.object.name]?.id;

  const slide = useMemo(() => canvasTexture(1280, 720, drawSlide), []);
  const agenda = useMemo(() => canvasTexture(900, 520, drawAgenda), []);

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
              follow={o.id === "agenda" ? agendaRef : undefined}
            />
          ),
      )}
      {/* slide on the projector screen */}
      <mesh position={[-0.9, 1.86, BACK_Z + 0.042]}>
        <planeGeometry args={[2.84, 1.6]} />
        <meshBasicMaterial map={slide} toneMapped={false} />
      </mesh>
      {/* agenda written on the frosted glass board (left wall) */}
      {
        <group
          ref={agendaRef}
          position={[LEFT_X, 1.75, 0.2]}
          rotation={[0, Math.PI / 2, 0]}
        >
          <mesh position={[0, 0, 0.066]}>
            <planeGeometry args={[2.2, 1.27]} />
            <meshBasicMaterial map={agenda} transparent toneMapped={false} />
          </mesh>
        </group>
      }
    </group>
  );
}

useGLTF.preload(URL);

"use client";

// The meeting room as baked in Blender (infra/blender/build_meeting.py -> public/models/meeting.glb).
// A separate room from the main office. Live content (slide, agenda) is drawn on top at the same
// coordinates as the Blender layout.
import { useGLTF } from "@react-three/drei";
import type { ThreeEvent } from "@react-three/fiber";
import { Suspense, useMemo, useRef, useState } from "react";
import type { Group } from "three";
import type { AgentId, AgentLook } from "./agents";
import { useBakedMeshes, useCutaway, useHoverTint } from "./baked";
import { useHover } from "./hover";
import { Label } from "./Label";
import { MeetingButton } from "./MeetingButton";
import { MeetingTeam } from "./MeetingTeam";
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
  obj_door_glass: { id: "office" },
};
const LEFT_ONLY = ["wall_left", "obj_agenda"]; // the agenda board hangs on the left wall
const RIGHT_ONLY = ["wall_right"];

const idOf = (name: string) => OBJECTS[name]?.id;

export function MeetingModel({
  onSelect,
  team,
  onGreet,
}: {
  onSelect: (id: string) => void;
  team: AgentLook[];
  onGreet: (id: AgentId) => boolean;
}) {
  // the agents exist only during a meeting; going to the other room ends it
  const [meeting, setMeeting] = useState<
    "none" | "arriving" | "on" | "leaving"
  >("none");
  const { scene } = useGLTF(URL);
  const meshes = useBakedMeshes(scene);
  const { hot, events, leave } = useHover(idOf);
  const agendaRef = useRef<Group>(null);
  useCutaway(meshes, LEFT_ONLY, RIGHT_ONLY, [agendaRef]); // agenda text belongs to the left wall
  useHoverTint(meshes, idOf, hot);

  const slide = useMemo(() => canvasTexture(1280, 720, drawSlide), []);
  const agenda = useMemo(() => canvasTexture(900, 520, drawAgenda), []);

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
      {(meeting === "none" || meeting === "on") && (
        <MeetingButton
          text={meeting === "none" ? "Start meeting" : "Stop meeting"}
          onClick={() =>
            setMeeting(meeting === "none" ? "arriving" : "leaving")
          }
        />
      )}
      {meeting !== "none" && (
        <Suspense fallback={null}>
          <MeetingTeam
            team={team}
            leaving={meeting === "leaving"}
            door={meshes.obj_door_glass}
            onDone={() => setMeeting(meeting === "leaving" ? "none" : "on")}
            onGreet={onGreet}
          />
        </Suspense>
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

"use client";

// The office scene. Performance rules (docs/SPECS.md §7):
// - frameloop="demand": nothing moves -> no frames are drawn (GPU idle, laptop stays cool)
// - pixel ratio capped at 1.5, no realtime shadow maps (contact shadow is rendered once)
// - fixed isometric camera: 2 angles + a little zoom, no free orbit
// - labels are HTML overlays, not 3D text
import { ContactShadows, OrbitControls } from "@react-three/drei";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Suspense, useEffect, useRef, useState } from "react";
import { NeutralToneMapping, Vector3 } from "three";
import { MeetingModel } from "./MeetingModel";
import { OfficeModel } from "./OfficeModel";
import { Room } from "./Room";

type Controls = {
  update: () => void;
  minZoom: number;
  maxZoom: number;
  target: Vector3;
};

type RoomId = "office" | "meeting";

// Each room is its own baked model. target = what the camera looks at; fit = how many metres of room
// must fit across the window (width, height) at the default zoom.
const ROOMS: Record<
  RoomId,
  { label: string; target: Vector3; fit: [number, number] }
> = {
  office: {
    label: "Office",
    target: new Vector3(1.8, 1.3, 0),
    fit: [18.5, 12.5],
  }, // square + manager box
  meeting: {
    label: "Meeting room",
    target: new Vector3(0, 1.2, 0.2),
    fit: [13.5, 9.5],
  },
};
const RADIUS = 40;
const ELEVATION = 0.6; // ~34 degrees above the floor, close to true isometric
const ANGLES = [Math.PI / 4, -Math.PI / 4]; // angle 1: from front-right, angle 2: from front-left

function camPos(az: number, target: Vector3): [number, number, number] {
  const flat = RADIUS * Math.cos(ELEVATION);
  return [
    target.x + flat * Math.sin(az),
    target.y + RADIUS * Math.sin(ELEVATION),
    target.z + flat * Math.cos(az),
  ];
}

/** Swings the camera between the two angles; renders frames only while it moves. */
function CameraRig({
  angle,
  target,
  onSide,
}: {
  angle: number;
  target: Vector3;
  onSide: (s: "left" | "right") => void;
}) {
  const az = useRef(ANGLES[0]);
  const side = useRef<"left" | "right">("left");
  const { camera, invalidate } = useThree();
  const controls = useThree((s) => s.controls) as unknown as Controls | null;

  // new room (or first mount): jump straight to the same angle around the new room's centre
  useEffect(() => {
    camera.position.set(...camPos(az.current, target));
    camera.lookAt(target);
    controls?.target.copy(target);
    controls?.update();
    invalidate();
  }, [camera, target, controls, invalidate]);

  useEffect(() => {
    if (ANGLES[angle] !== az.current) invalidate(); // start the swing
  }, [angle, invalidate]);

  useFrame((_, dt) => {
    const goal = ANGLES[angle];
    const diff = goal - az.current;
    if (Math.abs(diff) < 1e-4) return;
    az.current += diff * Math.min(1, dt * 5);
    if (Math.abs(goal - az.current) < 1e-3) az.current = goal;
    camera.position.set(...camPos(az.current, target));
    camera.lookAt(target);
    controls?.update();
    // show the side wall that is behind the room, never the one between camera and room
    const s = az.current >= 0 ? "left" : "right";
    // flip mid-swing, and always re-sync once the camera has arrived, so the walls can never
    // stay stale (seen once: the window wall hidden at angle 2 after a hot reload)
    if (s !== side.current || az.current === goal) {
      side.current = s;
      onSide(s);
    }
    invalidate();
  });
  return null;
}

/** Fits the room to the window and limits zoom to "a little". */
function ZoomFit({
  zoomNudge,
  fit,
}: {
  zoomNudge: { n: number; dir: number };
  fit: [number, number];
}) {
  const { camera, size, invalidate } = useThree();
  const controls = useThree((s) => s.controls) as unknown as Controls | null;
  const base = Math.min(size.width / fit[0], size.height / fit[1]);

  useEffect(() => {
    camera.zoom = base;
    camera.updateProjectionMatrix();
    invalidate();
  }, [base, camera, invalidate]);

  useEffect(() => {
    if (!controls) return;
    controls.minZoom = base * 0.8;
    controls.maxZoom = base * 1.9;
  }, [base, controls]);

  useEffect(() => {
    if (!zoomNudge.n) return;
    camera.zoom = Math.min(
      base * 1.9,
      Math.max(base * 0.8, camera.zoom * (zoomNudge.dir > 0 ? 1.15 : 1 / 1.15)),
    );
    camera.updateProjectionMatrix();
    invalidate();
  }, [zoomNudge, base, camera, invalidate]);
  return null;
}

/** Draw calls / triangles / frames drawn so far (shown with ?stats). Writes to its own <div>,
 *  never React state, so watching the numbers does not itself cause re-renders. */
function Stats() {
  const gl = useThree((s) => s.gl);
  useEffect(() => {
    const el = document.createElement("div");
    el.className =
      "absolute right-4 top-4 rounded-lg bg-black/70 px-3 py-2 font-mono text-xs text-white";
    gl.domElement.parentElement?.appendChild(el);
    const id = setInterval(() => {
      const r = gl.info.render;
      el.textContent = `draw calls ${r.calls} · triangles ${r.triangles.toLocaleString()} · frames ${r.frame}`;
    }, 500);
    return () => {
      clearInterval(id);
      el.remove();
    };
  }, [gl]);
  return null;
}

const INFO: Record<string, { title: string; body: string }> = {
  plan: {
    title: "Plan board",
    body: "The crew's plan for the week. Later: live from the agents' tasks.",
  },
  notice: {
    title: "Notice board",
    body: "Rules every agent follows: approvals, budget, standup time.",
  },
  desk: {
    title: "Build desk",
    body: "Where an agent works on its own computer (sandbox).",
  },
  vault: { title: "Vault", body: "Files and documents the crew produced." },
  screen: {
    title: "Screen",
    body: "Slides for the meeting. Later: what the agents present.",
  },
  agenda: {
    title: "Agenda",
    body: "Topics for this meeting. Later: written by the manager agent.",
  },
  table: {
    title: "Team table",
    body: "Seats 8. Later: agents sit here during meetings and the standup.",
  },
  manager: { title: "Manager room", body: "The manager agent's glass office." },
};

export default function OfficeCanvas() {
  const [angle, setAngle] = useState(0);
  const [room, setRoom] = useState<RoomId>("office");
  const [side, setSide] = useState<"left" | "right">("left");
  const [zoomNudge, setZoomNudge] = useState({ n: 0, dir: 1 });
  const [selected, setSelected] = useState<string | null>(null);
  const [showStats, setShowStats] = useState(false);
  const [blockout, setBlockout] = useState(false); // ?blockout shows the old code-built room

  // doors move between rooms: the office's Meeting room door, the meeting room's glass door
  const go = (r: RoomId) => {
    setSelected(null);
    setRoom(r);
  };
  const select = (id: string) => {
    if (id === "meeting") go("meeting");
    else if (id === "office") go("office");
    else setSelected(id);
  };

  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    setShowStats(q.has("stats"));
    setBlockout(q.has("blockout"));
  }, []);

  return (
    <div className="relative h-full w-full">
      <Canvas
        orthographic
        frameloop="demand"
        dpr={[1, 1.5]}
        camera={{
          position: camPos(ANGLES[0], ROOMS.office.target),
          zoom: 50,
          near: 0.1,
          far: 200,
        }}
        gl={{ antialias: true, powerPreference: "high-performance" }}
        onCreated={({ gl }) => {
          gl.toneMapping = NeutralToneMapping;
        }}
        onPointerMissed={() => setSelected(null)}
      >
        <hemisphereLight args={["#ffffff", "#e9ddcc", 1.25]} />
        <directionalLight position={[6, 12, 8]} intensity={1.5} />
        <ambientLight intensity={0.2} />

        {blockout ? (
          <>
            <Room side={side} onSelect={setSelected} />
            {/* soft grounding shadows, rendered ONCE (frames=1) instead of realtime shadow maps */}
            <ContactShadows
              position={[0, 0.012, 0]}
              scale={10.4}
              resolution={1024}
              blur={2.6}
              opacity={0.42}
              far={3}
              frames={1}
              color="#5b4b3a"
            />
          </>
        ) : (
          // baked Blender model: lighting is in the textures, the lights above only touch the padlock
          <Suspense fallback={null}>
            {room === "office" ? (
              <OfficeModel onSelect={select} />
            ) : (
              <MeetingModel onSelect={select} />
            )}
          </Suspense>
        )}

        <OrbitControls
          makeDefault
          enableRotate={false}
          enablePan={false}
          enableDamping={false}
          zoomSpeed={0.6}
          target={ROOMS[room].target}
        />
        <CameraRig angle={angle} target={ROOMS[room].target} onSide={setSide} />
        <ZoomFit zoomNudge={zoomNudge} fit={ROOMS[room].fit} />
        {showStats && <Stats />}
      </Canvas>

      {/* controls */}
      <div className="pointer-events-none absolute inset-x-0 bottom-6 flex justify-center">
        <div className="pointer-events-auto flex items-center gap-1 rounded-2xl bg-white/90 p-1.5 shadow-[0_8px_30px_rgba(0,0,0,0.08)] backdrop-blur">
          {(Object.keys(ROOMS) as RoomId[]).map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => go(r)}
              className={`rounded-xl px-4 py-2 text-sm font-medium transition ${room === r ? "bg-zinc-900 text-white" : "text-zinc-600 hover:bg-zinc-100"}`}
            >
              {ROOMS[r].label}
            </button>
          ))}
          <span className="mx-1 h-6 w-px bg-zinc-200" />
          {["Angle 1", "Angle 2"].map((label, i) => (
            <button
              key={label}
              type="button"
              onClick={() => setAngle(i)}
              className={`rounded-xl px-4 py-2 text-sm font-medium transition ${angle === i ? "bg-blue-600 text-white" : "text-zinc-600 hover:bg-zinc-100"}`}
            >
              {label}
            </button>
          ))}
          <span className="mx-1 h-6 w-px bg-zinc-200" />
          <button
            type="button"
            aria-label="Zoom out"
            onClick={() => setZoomNudge((z) => ({ n: z.n + 1, dir: -1 }))}
            className="h-9 w-9 rounded-xl text-lg text-zinc-600 hover:bg-zinc-100"
          >
            −
          </button>
          <button
            type="button"
            aria-label="Zoom in"
            onClick={() => setZoomNudge((z) => ({ n: z.n + 1, dir: 1 }))}
            className="h-9 w-9 rounded-xl text-lg text-zinc-600 hover:bg-zinc-100"
          >
            +
          </button>
        </div>
      </div>

      {selected && INFO[selected] && (
        <div className="absolute bottom-24 left-1/2 w-72 -translate-x-1/2 rounded-2xl bg-white p-4 shadow-[0_8px_30px_rgba(0,0,0,0.10)]">
          <div className="text-sm font-semibold text-zinc-900">
            {INFO[selected].title}
          </div>
          <div className="mt-1 text-sm text-zinc-500">
            {INFO[selected].body}
          </div>
        </div>
      )}
    </div>
  );
}

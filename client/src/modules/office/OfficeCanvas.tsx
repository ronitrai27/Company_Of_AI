"use client";

// The office scene. Performance rules (docs/SPECS.md §7):
// - frameloop="demand": nothing moves -> no frames are drawn (GPU idle, laptop stays cool)
// - pixel ratio capped at 1.5, no realtime shadow maps (contact shadow is rendered once)
// - fixed isometric camera: 2 angles + a little zoom, no free orbit
// - labels are HTML overlays, not 3D text
import { ContactShadows, useGLTF } from "@react-three/drei";
import { Canvas, type RootState, useFrame, useThree } from "@react-three/fiber";
import { Suspense, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { NeutralToneMapping } from "three";
import { AgentSheet } from "@/modules/agent/AgentSheet";
import { useAgentSettings } from "@/modules/agent/useAgentSettings";
import { useFullView } from "@/modules/shell/store";
import { useOfficeDialog } from "@/modules/vault/store";
import { Agent } from "./Agent";
import type { AgentId, AgentLook } from "./agents";
import {
  type BackgroundId,
  backgroundImage,
  backgroundUrl,
} from "./backgrounds";
import { Camera, type ZoomTo } from "./Camera";
import { DecorDialog } from "./DecorDialog";
import { ITEMS, modelOf, SLOTS, type SlotId, slotOf } from "./decor";
import { loadLook, useLook } from "./look";
import { MeetingModel } from "./MeetingModel";
import { OfficeDecor } from "./OfficeDecor";
import { OfficeModel } from "./OfficeModel";
import { PlanDialog } from "./PlanDialog";
import { Room } from "./Room";
import RoomCards from "./RoomCards";
import { saveRoomPicture } from "./saveRoomPicture";
import { useUpload } from "./upload";
import ViewControls from "./ViewControls";
import { ROOMS, type RoomId } from "./view";

/** Put next to a model inside its Suspense: calls back once the room has really been drawn. */
function Shown({ onReady }: { onReady: (ready: boolean) => void }) {
  const done = useRef(false);
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => invalidate(), [invalidate]);
  useFrame(() => {
    if (done.current) return;
    done.current = true;
    requestAnimationFrame(() => onReady(true));
  });
  return null;
}

/** Stands in for a model that is still downloading. */
function Waiting({ onReady }: { onReady: (ready: boolean) => void }) {
  useEffect(() => onReady(false), [onReady]);
  return null;
}

/** Draw calls / triangles / frames drawn so far (shown with ?stats). Writes to its own <div>,
 *  never React state, so watching the numbers does not itself cause re-renders. */
function Stats() {
  const gl = useThree((s) => s.gl);
  useEffect(() => {
    const el = document.createElement("div");
    el.className =
      "absolute left-4 top-16 rounded-lg bg-black/70 px-3 py-2 font-mono text-xs text-white";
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
  notice: {
    title: "Notice board",
    body: "Rules every agent follows: approvals, budget, standup time.",
  },
  desk: {
    title: "Build desk",
    body: "Where an agent works on its own computer (sandbox).",
  },
  screen: {
    title: "Screen",
    body: "Slides for the meeting. Later: what the agents present.",
  },
  agenda: {
    title: "Agenda",
    body: "Topics for this meeting. Later: written by the manager agent.",
  },
  pm: {
    title: "Product room",
    body: "The product manager's glass office.",
  },
  manager: { title: "Manager room", body: "The manager agent's glass office." },
};

export default function OfficeCanvas({
  onReady,
}: {
  onReady: (ready: boolean) => void;
}) {
  const getScene = useRef<RootState["get"] | null>(null);
  const [angle, setAngle] = useState(0);
  const [room, setRoom] = useState<RoomId>("office");
  const [side, setSide] = useState<"left" | "right">("left");
  const [zoomTo, setZoomTo] = useState<ZoomTo>({ n: 0, to: "in" });
  const { full, setFull } = useFullView();
  const [hand, setHand] = useState(false); // dragging moves the room, and clicks do nothing
  const background = useLook((s) => s.background);
  const uploaded = useUpload((s) => s.url);
  const [selected, setSelected] = useState<string | null>(null);
  const [decor, setDecor] = useState<SlotId | null>(null); // what is being changed
  const [called, setCalled] = useState<{ id: AgentId; n: number } | null>(null);
  const calls = useRef(0);
  const [opened, setOpened] = useState<AgentId | null>(null); // whose sheet is out
  const { team, loaded, settingsOf, save } = useAgentSettings();
  const openedAgent = team.find((a) => a.id === opened);
  const [showStats, setShowStats] = useState(false);
  const [blockout, setBlockout] = useState(false); // ?blockout shows the old code-built room

  // doors move between rooms: the office's Meeting room door, the meeting room's glass door
  const go = (r: RoomId) => {
    setCalled(null);
    setSelected(null);
    setDecor(null);
    setOpened(null);
    setRoom(r);
  };
  /** Open the dialog for one place in the office. */
  const change = (id: SlotId) => {
    const slot = slotOf(id);
    // get its models ready, so a choice shows at once
    for (const item of ITEMS[slot.kind]) useGLTF.preload(modelOf(id, item.id));
    if (slot.leftWall) {
      // that wall is only seen from the right, and not in full view
      setAngle(0);
      setFull(false);
    }
    setSelected(null);
    setOpened(null);
    setDecor(id);
  };
  /** Something that can be changed was clicked. The Vault opens instead, unless the user is decorating. */
  const pick = (id: SlotId) => {
    if (hand) return;
    if (id === "vault" && !decor) {
      setSelected(null);
      setOpened(null);
      useOfficeDialog.getState().openVault();
    } else change(id);
  };
  /** The Decor button: starts with the first thing you can change; its Next button shows the others. */
  const toggleDecor = () => {
    if (decor) return setDecor(null);
    go("office");
    change(SLOTS[0].id);
  };
  const select = (id: string) => {
    if (hand) return;
    if (id === "meeting") go("meeting");
    else if (id === "office") go("office");
    else {
      setDecor(null);
      setOpened(null);
      setSelected(id);
    }
  };

  const openSheet = (id: AgentId) => {
    setSelected(null);
    setDecor(null);
    if (loaded) setOpened(id);
  };
  /** An agent was clicked: it answers with its gesture and its sheet opens, unless we are dragging the room. */
  const greet = (id: AgentId) => {
    if (!hand) openSheet(id);
    return !hand;
  };
  /** A face in the bar was clicked: the same, for the agent in the office. */
  const callAgent = ({ id }: AgentLook) => {
    go("office");
    openSheet(id);
    setCalled({ id, n: ++calls.current });
  };
  const changeBackground = (id: BackgroundId) =>
    useLook.getState().setBackground(id);

  const savePicture = async () => {
    const state = getScene.current?.();
    if (!state) return;
    try {
      await saveRoomPicture(state, backgroundUrl(background, uploaded), room);
    } catch {
      toast.error("Couldn't save the room picture. Try again.");
    }
  };

  useEffect(() => {
    loadLook();
    useUpload.getState().load();
    const q = new URLSearchParams(window.location.search);
    setShowStats(q.has("stats"));
    setBlockout(q.has("blockout"));
  }, []);

  // Escape closes the sheet or the dialog, and then leaves full view
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      if (opened) setOpened(null);
      else if (decor) setDecor(null);
      else setFull(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [opened, decor, setFull]);

  // leaving the page also leaves full view
  useEffect(() => () => setFull(false), [setFull]);

  return (
    <div
      className="relative h-full w-full bg-white bg-cover bg-center"
      style={{ backgroundImage: backgroundImage(background, uploaded) }}
    >
      <Canvas
        orthographic
        frameloop="demand"
        dpr={[1, 1.5]}
        resize={{ scroll: false, debounce: 0 }} // follow the sidebar while it slides
        camera={{ near: 0.1, far: 200 }} // Camera.tsx places it
        gl={{
          antialias: true,
          powerPreference: "high-performance",
        }}
        onCreated={({ gl, get }) => {
          gl.toneMapping = NeutralToneMapping;
          getScene.current = get;
        }}
        onPointerMissed={() => setSelected(null)}
      >
        <hemisphereLight args={["#ffffff", "#e9ddcc", 1.25]} />
        <directionalLight position={[6, 12, 8]} intensity={1.5} />
        <ambientLight intensity={0.8} />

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
          // baked Blender model: lighting is in the textures, the lights above only touch the agents and the padlock
          <Suspense fallback={<Waiting onReady={onReady} />}>
            {room === "office" ? (
              <>
                <OfficeModel onSelect={select} labels={!decor} />
                <OfficeDecor picked={decor} onPick={pick} />
                {team.map((look) => (
                  <Agent
                    key={look.id}
                    look={look}
                    onGreet={() => greet(look.id)}
                    called={called?.id === look.id ? called.n : 0}
                  />
                ))}
              </>
            ) : (
              <MeetingModel onSelect={select} team={team} onGreet={greet} />
            )}
            <Shown onReady={onReady} />
          </Suspense>
        )}

        <Camera
          room={room}
          angle={angle}
          full={full}
          zoomTo={zoomTo}
          hand={hand}
          show={decor ? slotOf(decor).label : undefined}
          onSide={setSide}
        />
        {showStats && <Stats />}
      </Canvas>

      <RoomCards room={room} onRoom={go} />
      <ViewControls
        agents={team}
        onAgent={callAgent}
        name={ROOMS[room].name}
        angle={angle}
        full={full}
        onFull={setFull}
        onAngle={setAngle}
        onZoom={(to) => setZoomTo((z) => ({ n: z.n + 1, to }))}
        hand={hand}
        onHand={setHand}
        background={background}
        onBackground={changeBackground}
        onSavePicture={savePicture}
        decor={decor !== null}
        onDecor={toggleDecor}
      />

      {selected && INFO[selected] && (
        <div className="absolute bottom-40 left-1/2 w-72 -translate-x-1/2 rounded-2xl bg-white p-4 shadow-[0_8px_30px_rgba(0,0,0,0.10)]">
          <div className="text-sm font-semibold text-zinc-900">
            {INFO[selected].title}
          </div>
          <div className="mt-1 text-sm text-zinc-500">
            {INFO[selected].body}
          </div>
        </div>
      )}

      {openedAgent && (
        <AgentSheet
          key={openedAgent.id}
          agent={openedAgent}
          saved={settingsOf(openedAgent.id)}
          onSave={(settings) => save(openedAgent.id, settings)}
          onClose={() => setOpened(null)}
        />
      )}

      {selected === "plan" && <PlanDialog onClose={() => setSelected(null)} />}

      {decor && (
        <DecorDialog
          picked={decor}
          onPick={change}
          onClose={() => setDecor(null)}
        />
      )}
    </div>
  );
}

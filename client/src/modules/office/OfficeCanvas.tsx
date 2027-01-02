"use client";

// The office scene. Performance rules (docs/SPECS.md §7):
// - frameloop="demand": nothing moves -> no frames are drawn (GPU idle, laptop stays cool)
// - pixel ratio capped at 1.5, no realtime shadow maps (contact shadow is rendered once)
// - fixed isometric camera: 2 angles + a little zoom, no free orbit
// - labels are HTML overlays, not 3D text
import { ContactShadows, useGLTF } from "@react-three/drei";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { NeutralToneMapping } from "three";
import { AgentSheet } from "@/modules/agent/AgentSheet";
import { useAgentSettings } from "@/modules/agent/useAgentSettings";
import { BoardDialog } from "@/modules/board/BoardDialog";
import { useBoardLive } from "@/modules/board/store";
import { useFullView, useStyleButton } from "@/modules/shell/store";
import { useOfficeDialog } from "@/modules/vault/store";
import { startCall } from "@/modules/voice/call";
import { useVoice } from "@/modules/voice/store";
import { Agent } from "./Agent";
import { type AgentId, type AgentLook, MANAGER, RESEARCHER } from "./agents";
import { type BackgroundId, backgroundImage } from "./backgrounds";
import { Camera, type ZoomTo } from "./Camera";
import { DecorDialog } from "./DecorDialog";
import { ITEMS, modelOf, type SlotId, SURFACES, slotOf } from "./decor";
import { loadLook, useLook } from "./look";
import { Manager } from "./Manager";
import { MeetingModel } from "./MeetingModel";
import { OfficeDecor } from "./OfficeDecor";
import { OfficeModel } from "./OfficeModel";
import { Researcher } from "./Researcher";
import { Room } from "./Room";
import RoomCards from "./RoomCards";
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
  const [angle, setAngle] = useState(0);
  const [room, setRoom] = useState<RoomId>("office");
  const [side, setSide] = useState<"left" | "right">("left");
  const [zoomTo, setZoomTo] = useState<ZoomTo>({ n: 0, to: "in" });
  const { full, setFull } = useFullView();
  const [hand, setHand] = useState(false); // dragging moves the room, and clicks do nothing
  const background = useLook((s) => s.background);
  const uploaded = useUpload((s) => s.url);
  const [selected, setSelected] = useState<string | null>(null);
  const [decor, setDecor] = useState<SlotId | "style" | null>(null); // what is being changed
  const [called, setCalled] = useState<{ id: AgentId; n: number } | null>(null);
  const calls = useRef(0);
  const wave = useVoice((s) => s.wave); // who you called with your voice
  const [opened, setOpened] = useState<AgentId | null>(null); // whose sheet is out
  const { team, state, settingsOf, save, layOff, hire } = useAgentSettings();
  useBoardLive();
  const inOffice = team.filter((a) => !a.laidOff);
  const openedAgent = inOffice.find((a) => a.id === opened);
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
  /** Open the dialog for the whole office: looks, walls, floor. */
  const changeStyle = () => {
    for (const { id, items } of SURFACES)
      for (const item of items)
        if (item.id !== "original") useGLTF.preload(modelOf(id, item.id));
    setSelected(null);
    setOpened(null);
    setDecor("style");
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
  /** The Decor button: starts with the whole office. */
  const toggleDecor = () => {
    if (decor) return setDecor(null);
    go("office");
    changeStyle();
  };
  // the button in the header does the same as the Decor button
  const toggle = useRef(toggleDecor);
  useEffect(() => {
    toggle.current = toggleDecor;
  });
  useEffect(() => useStyleButton.subscribe(() => toggle.current()), []);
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

  const openBoard = useCallback((list: "open" | "done") => {
    setDecor(null);
    setOpened(null);
    setSelected(list === "done" ? "plan_done" : "plan");
  }, []);

  const openSheet = (id: AgentId) => {
    setSelected(null);
    setDecor(null);
    if (state === "loaded") setOpened(id);
  };
  /** An agent was clicked. The mic is open: you want to talk, so it is called, and waves like when its name is said.
   *  Otherwise, or in the middle of a call: it answers with its gesture and its sheet opens. */
  const greet = (id: AgentId) => {
    if (hand) return false;
    const { can, on, call } = useVoice.getState();
    if (can && on && !call) {
      setSelected(null);
      setOpened(null);
      startCall(id);
      return false;
    }
    openSheet(id);
    return true;
  };
  /** A face in the bar was clicked: its gesture and its sheet, also with an open mic. */
  const callAgent = ({ id }: AgentLook) => {
    go("office");
    openSheet(id);
    setCalled({ id, n: ++calls.current });
  };
  // They wave in the office, so that is where you have to be
  useEffect(() => {
    if (wave) setRoom("office");
  }, [wave]);
  const changeBackground = (id: BackgroundId) =>
    useLook.getState().setBackground(id);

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
        onCreated={({ gl }) => {
          gl.toneMapping = NeutralToneMapping;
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
                <OfficeModel
                  onSelect={select}
                  onBoard={openBoard}
                  labels={!decor}
                />
                <OfficeDecor picked={decor} onPick={pick} />
                {/* not before we know who was laid off */}
                {(state === "loading" ? [] : inOffice).map((look) => {
                  const Body =
                    look.id === MANAGER
                      ? Manager
                      : look.id === RESEARCHER
                        ? Researcher
                        : Agent;
                  return (
                    <Body
                      key={look.id}
                      look={look}
                      onGreet={() => greet(look.id)}
                      called={called?.id === look.id ? called.n : 0}
                      waved={wave?.id === look.id ? wave.n : 0}
                    />
                  );
                })}
              </>
            ) : (
              <MeetingModel onSelect={select} team={inOffice} onGreet={greet} />
            )}
            {state === "loading" ? (
              <Waiting onReady={onReady} />
            ) : (
              <Shown onReady={onReady} />
            )}
          </Suspense>
        )}

        <Camera
          room={room}
          angle={angle}
          full={full}
          zoomTo={zoomTo}
          hand={hand}
          show={decor && decor !== "style" ? slotOf(decor).label : undefined}
          onSide={setSide}
        />
        {showStats && <Stats />}
      </Canvas>

      <RoomCards room={room} onRoom={go} />
      <ViewControls
        team={team}
        onAgent={callAgent}
        onHire={({ id }) => hire(id)}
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
          onLayOff={
            openedAgent.id === MANAGER
              ? undefined
              : async () => {
                  const ok = await layOff(openedAgent.id);
                  if (ok) setOpened(null); // or it would open again when they are hired
                  return ok;
                }
          }
          onClose={() => setOpened(null)}
        />
      )}

      {(selected === "plan" || selected === "plan_done") && (
        <BoardDialog
          first={selected === "plan" ? "open" : "done"}
          onClose={() => setSelected(null)}
        />
      )}

      {decor && (
        <DecorDialog
          picked={decor}
          onPick={change}
          onStyle={changeStyle}
          onClose={() => setDecor(null)}
        />
      )}
    </div>
  );
}

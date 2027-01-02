// One voice call in the browser: the room, the microphone and the agent's voice. What is said is in the store, for the bar.
// Contract: shared/call.schema.json
import type { Room } from "livekit-client";
import { toast } from "sonner";
import { z } from "zod";
import { type AgentId, MANAGER } from "@/modules/office/agents";
import { type Call, useVoice } from "./store";

const RoomKey = z.object({ url: z.string(), token: z.string() });
const News = z.object({
  type: z.string(),
  text: z.string().optional(),
  message: z.string().optional(),
});

const TOPIC = "call";
const QUIET_DB = 52; // below -52 dB is the room, above -14 dB is loud
const LOUD_DB = 14;
const MICROPHONE = {
  echoCancellation: true, // or the agent hears itself and stops
  noiseSuppression: true,
  autoGainControl: true,
};
const WHY: Record<number, string> = {
  409: "They are laid off. Hire them again under View all in the office.",
  503: "The voice needs SARVAM_API_KEY in your .env file.",
};

let room: Room | null = null;
let ear: { analyser: AnalyserNode; cleanup: () => Promise<void> } | null = null;
const wave = new Float32Array(1024);

/** How loud you are right now, 0 to 1. For the mic icon, which asks on every frame. */
export function micLevel() {
  if (!ear) return 0;
  ear.analyser.getFloatTimeDomainData(wave);
  let sum = 0;
  for (const v of wave) sum += v * v;
  const decibel = 10 * Math.log10(sum / wave.length + 1e-9);
  return Math.min(1, Math.max(0, (decibel + QUIET_DB) / (QUIET_DB - LOUD_DB)));
}

const change = (part: Partial<Call>) =>
  useVoice.setState(({ call }) => ({ call: call && { ...call, ...part } }));

/** `rest`: what is said right after the name. Without it the agent was clicked. */
export async function startCall(
  agent: AgentId,
  rest: () => Promise<string> = async () => "",
) {
  hangUp();
  useVoice.setState(({ wave }) => ({
    wave: { id: agent, n: (wave?.n ?? 0) + 1 },
    call: {
      agent,
      status: "connecting",
      muted: false,
      who: "agent",
      text: "",
      mood: "quiet",
      looking: false,
    },
  }));
  const kit = await import("livekit-client"); // only who calls has to load it
  const mine = new kit.Room({ audioCaptureDefaults: MICROPHONE });
  room = mine;
  const { RoomEvent, Track } = kit;
  mine
    .on(RoomEvent.DataReceived, (bytes, _who, _kind, topic) => {
      if (topic === TOPIC && room === mine)
        hear(News.parse(JSON.parse(new TextDecoder().decode(bytes))));
    })
    .on(RoomEvent.TrackSubscribed, (track) => {
      if (track.kind === Track.Kind.Audio) track.attach();
    })
    .on(RoomEvent.AudioPlaybackStatusChanged, () => {
      if (mine.canPlaybackAudio) return;
      toast("Click anywhere to hear them.");
      window.addEventListener("pointerdown", () => mine.startAudio(), {
        once: true,
      });
    })
    .on(RoomEvent.ParticipantDisconnected, () => over(mine))
    .on(RoomEvent.Disconnected, () => over(mine));

  try {
    const res = await fetch("/api/calls", {
      method: "POST",
      body: JSON.stringify({ agent }),
    });
    if (!res.ok) throw new Error(WHY[res.status] ?? "Try again.");
    const { url, token } = RoomKey.parse(await res.json());
    if (room !== mine) return;
    await mine.connect(url, token);
    const said = await rest(); // the browser stops listening, and the call begins to
    if (room !== mine) return;
    const mic = await mine.localParticipant.setMicrophoneEnabled(true);
    if (room !== mine) return;
    if (mic?.audioTrack)
      ear = kit.createAudioAnalyser(mic.audioTrack, { fftSize: 1024 });
    await tell(mine, { type: "ready", said: said.slice(0, 2000) });
    change({ status: "on" });
  } catch (error) {
    if (room !== mine) return;
    over(mine);
    toast.error("The call didn't start.", { description: explain(error) });
  }
}

const tell = (to: Room, message: { type: string; said?: string }) =>
  to.localParticipant.publishData(
    new TextEncoder().encode(JSON.stringify(message)),
    { reliable: true, topic: TOPIC },
  );

/** Back from the whiteboard: now the agent tells what it saw. */
export function looked() {
  if (!room || !useVoice.getState().call?.looking) return;
  change({ looking: false });
  tell(room, { type: "looked" }).catch(() => {}); // the agent doesn't wait for ever
}

function explain(error: unknown) {
  const name = error instanceof Error ? error.name : "";
  if (name === "NotAllowedError")
    return "Allow the microphone for this page in your browser.";
  if (name === "NotFoundError") return "No microphone found.";
  return name === "Error" ? (error as Error).message : "Try again.";
}

const moodNow = () => useVoice.getState().call?.mood;

function hear({ type, text = "", message }: z.infer<typeof News>) {
  if (type === "text" || type === "turn") change({ who: "you", text });
  else if (type === "agent") change({ who: "agent", text });
  else if (type === "speech" || type === "resume")
    change({ mood: "listening" });
  else if (type === "thinking") change({ mood: "thinking" });
  else if (type === "speaking") change({ mood: "talking" });
  else if (type === "quiet") change({ mood: "quiet" });
  else if (type === "look") {
    change({ looking: true });
    const { walks, call } = useVoice.getState();
    if (!walks || call?.agent !== MANAGER) looked(); // nobody to watch
  }
  // a cough, or "haan": if the agent goes on, "speaking" comes next
  if ((type === "noise" || type === "turn") && moodNow() === "listening")
    change({ mood: "quiet" });
  if (type === "silent")
    toast("The call ended.", {
      description: "No words for 60 seconds.",
      duration: 10_000,
    });
  if (type === "error" && message) toast.error(message);
}

function over(old: Room) {
  if (room !== old) return;
  room = null;
  ear?.cleanup();
  ear = null;
  old.disconnect();
  useVoice.setState({ call: null });
}

/** Work that goes on, goes on. */
export function hangUp() {
  if (room) over(room);
}

export async function mute(muted: boolean) {
  await room?.localParticipant.setMicrophoneEnabled(!muted);
  change({ muted });
}

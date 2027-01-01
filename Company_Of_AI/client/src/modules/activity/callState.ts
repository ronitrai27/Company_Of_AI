// What the badge at the top says during a voice call: whose turn it is.
import type { Call } from "@/modules/voice/store";

export function callState({ status, mood, looking, muted }: Call): {
  text: string;
  /** the three squares blink */
  busy: boolean;
} {
  if (status === "connecting") return { text: "On the way", busy: true };
  if (mood === "talking") return { text: "Replying", busy: true };
  if (mood === "listening") return { text: "Listening", busy: true };
  if (looking) return { text: "Looking at the whiteboard", busy: true };
  if (mood === "thinking") return { text: "Thinking", busy: true };
  return { text: muted ? "Your mic is off" : "Listening", busy: false };
}

// Calling an agent by voice: is the browser waiting for a name, and the call that goes on now.
import { create } from "zustand";
import type { AgentId } from "@/modules/office/agents";
import type { Mood } from "@/modules/office/talk";

export type Call = {
  agent: AgentId;
  status: "connecting" | "on";
  muted: boolean;
  /** who said `text` */
  who: "you" | "agent";
  text: string;
  /** who talks right now; the agent in the office moves with it */
  mood: Mood;
  /** it is on its way to the whiteboard and back */
  looking: boolean;
};

type Voice = {
  /** there is a voice server, and this browser can listen */
  can: boolean;
  /** the user wants to call by name */
  on: boolean;
  /** the mic of the message box is in use, and a browser listens to one thing at a time */
  dictating: boolean;
  call: Call | null;
  /** the Manager is on screen, so he can walk to the whiteboard */
  walks: boolean;
  /** who has to wave. `n` goes up with every call */
  wave: { id: AgentId; n: number } | null;
  setOn: (on: boolean) => void;
};

const KEY = "call-by-name";
/** Listening starts by itself, until the user turns it off. */
export const wasOn = () => localStorage.getItem(KEY) !== "no";
export const isFirstTime = () => localStorage.getItem(KEY) === null;

export const useVoice = create<Voice>((set) => ({
  can: false,
  on: false,
  dictating: false,
  call: null,
  walks: false,
  wave: null,
  setOn: (on) => {
    localStorage.setItem(KEY, on ? "yes" : "no");
    set({ on });
  },
}));

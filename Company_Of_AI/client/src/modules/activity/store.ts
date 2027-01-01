// Whether the side panel is open, and whose work it shows. Any button in the app can change it.
import { create } from "zustand";
import type { AgentId, Teammate } from "@/modules/office/agents";

type Panel = {
  open: boolean;
  agent: AgentId;
  /** an older chat, or null for now */
  session: string | null;
  /** someone who can't work yet was chosen: they have no chats, only an empty mailbox */
  soon: Teammate | null;
  toggle: () => void;
  close: () => void;
  look: (agent: AgentId, session?: string | null) => void;
  lookSoon: (who: Teammate) => void;
  /** open the panel on this agent's current chat, or on an older one */
  openChat: (agent: AgentId, session?: string | null) => void;
};

export const useActivityPanel = create<Panel>((set) => ({
  open: false,
  agent: "rox",
  session: null,
  soon: null,
  toggle: () => set((s) => ({ open: !s.open })),
  close: () => set({ open: false }),
  look: (agent, session = null) => set({ agent, session, soon: null }),
  lookSoon: (soon) => set({ soon }),
  openChat: (agent, session = null) =>
    set({ open: true, agent, session, soon: null }),
}));

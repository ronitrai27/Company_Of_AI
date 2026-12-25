// What is written on the office whiteboard. Whoever makes a plan calls `write` and the board repaints.
// For now it holds a sample: nothing writes plans yet. Later the Manager's cards fill it.
import { create } from "zustand";

export type Plan = {
  title: string;
  /** the flow across the top, up to 3 are drawn */
  steps: string[];
  tasks: { text: string; done: boolean }[];
  due?: string;
  /** sticky notes, up to 3 are drawn */
  notes: string[];
};

const SAMPLE: Plan = {
  title: "Week 1 plan",
  steps: ["Research", "Outreach", "Launch"],
  tasks: [
    { text: "20 dentist leads, Pune", done: true },
    { text: "Cold email draft", done: true },
    { text: "Landing page v1", done: false },
    { text: "Book 3 demo calls", done: false },
  ],
  due: "Friday",
  notes: ["Ask founder before send", "Budget check", "Standup 9:00"],
};

export const usePlan = create<{ plan: Plan; write: (plan: Plan) => void }>(
  (set) => ({ plan: SAMPLE, write: (plan) => set({ plan }) }),
);

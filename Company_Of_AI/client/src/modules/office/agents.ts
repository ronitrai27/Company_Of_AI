// Who works in the office: where they stand, how they hold their arms, and what they do when clicked.
// The bodies come from infra/blender/build_agents.py. Sizes are in metres, y is up, z is towards their front.
import type { ArmPose, ArmSize, Point } from "./arm";

export type AgentId = "rox" | "riya" | "sara" | "karan";

/** The first agent and the front door: can't be laid off (the database refuses it too). */
export const MANAGER: AgentId = "rox";

/** One moment of a gesture. Everything left out stays as it is at rest. */
export type Moment = {
  left?: ArmPose;
  right?: ArmPose;
  jump?: number;
  lean?: number; // to the side, in radians
  nod?: number; // forward, in radians
  stretch?: number; // 0.1 = 10% taller and a little thinner
  thumb?: number; // 0 hidden, 1 out
  wink?: boolean;
  smile?: number; // 1 = happy, half-closed eyes
};

/** `at(t)`: the moment `t` seconds after the click. Moving in and out of it is done for you. */
export type Gesture = {
  name: string;
  seconds: number;
  at: (t: number) => Moment;
};

/** What the bar and the team list need to show someone. */
export type Teammate = {
  id: string;
  name: string;
  job: string;
  color: string;
};

export type AgentLook = Teammate & {
  id: AgentId;
  /** one line about what they do */
  work: string;
  /** what the role is told. Users add to it, they cannot replace it */
  persona: string;
  place: Point;
  height: number;
  shoulder: Point;
  arm: ArmSize;
  rest: ArmPose;
  /** clicking again plays the next one */
  gestures: Gesture[];
};

/** Someone we have hired once: in the office now, or laid off. */
export type Hired = AgentLook & { laidOff: boolean };

const wave = (t: number, perSecond: number) =>
  Math.sin(t * perSecond * Math.PI * 2);
/** Little hops, always at or above the ground. */
const hops = (t: number, perSecond: number, high: number) =>
  Math.abs(Math.sin(t * perSecond * Math.PI)) * high;

export const AGENTS: AgentLook[] = [
  {
    id: "rox",
    name: "ROX",
    job: "Manager",
    work: "Runs the team and turns goals into tasks",
    persona:
      "You are the manager and the front door of the company. You turn goals into cards, assign them, unblock the team, warn early about late goals and lead the standup.",
    color: "#3f58db",
    place: [7.55, 0, -1.9],
    height: 1.29,
    shoulder: [0.45, 0.74, 0.06],
    arm: [0.075, 0.1, 0.115],
    rest: { elbow: [0.46, 0.55, 0.32], hand: [0.14, 0.43, 0.5] }, // hands folded
    gestures: [
      {
        name: "thumbs up",
        seconds: 2.2,
        at: (t) => ({
          left: {
            // the arm points sideways, so the thumb clearly stands up from it
            elbow: [0.7, 0.7 + hops(t, 1.6, 0.03), 0.24],
            hand: [0.9, 0.84 + hops(t, 1.6, 0.06), 0.38],
          },
          thumb: 1,
          wink: t > 0.7 && t < 1.15,
          lean: -0.05,
          stretch: 0.03,
        }),
      },
      {
        name: "wave",
        seconds: 2.4,
        at: (t) => ({
          left: {
            elbow: [0.68, 0.86, 0.14],
            hand: [0.8 + wave(t, 1.8) * 0.12, 1.16, 0.18],
          },
          lean: 0.04 + wave(t, 0.9) * 0.03,
          smile: 1,
        }),
      },
    ],
  },
  {
    id: "riya",
    name: "Riya",
    job: "Product manager",
    work: "Plans the product and what comes next",
    persona:
      "You are the product manager. You turn user needs into a clear plan, decide what comes first and write short, testable requirements.",
    color: "#c3abf0",
    place: [6.35, 0, 2.7],
    height: 1.44,
    shoulder: [0.33, 0.63, 0.1],
    arm: [0.055, 0.078, 0.088],
    rest: { elbow: [0.27, 0.5, 0.29], hand: [0.1, 0.435, 0.375] },
    gestures: [
      {
        name: "wave",
        seconds: 2.4,
        at: (t) => ({
          left: {
            elbow: [0.46, 0.72, 0.16],
            hand: [0.52 + wave(t, 1.6) * 0.1, 0.98, 0.2],
          },
          lean: 0.05 + wave(t, 0.8) * 0.03,
          smile: 1,
        }),
      },
    ],
  },
  {
    id: "sara",
    name: "Sara",
    job: "GTM",
    work: "Finds leads and drafts outreach",
    persona:
      "You handle go-to-market. You build lead lists, keep the CRM current and write outreach and follow-ups.",
    color: "#f5866d",
    place: [0.2, 0, 4],
    height: 1.3,
    shoulder: [0.41, 0.55, 0.08],
    arm: [0.06, 0.085, 0.095],
    rest: { elbow: [0.41, 0.45, 0.27], hand: [0.28, 0.38, 0.4] },
    gestures: [
      {
        name: "dances",
        seconds: 2.8,
        at: (t) => ({
          left: { elbow: [0.62, 0.58, 0.16], hand: [0.52, 0.79, 0.16] },
          right: { elbow: [0.62, 0.58, 0.16], hand: [0.52, 0.79, 0.16] },
          lean: wave(t, 1) * 0.11,
          stretch: -hops(t, 2, 0.05),
          smile: 1,
        }),
      },
      {
        name: "big wave",
        seconds: 2.4,
        at: (t) => ({
          left: {
            elbow: [0.6, 0.66, 0.12],
            hand: [0.72 + wave(t, 2.2) * 0.13, 0.95, 0.16],
          },
          jump: hops(t, 2.2, 0.06),
          lean: wave(t, 1.1) * 0.05,
        }),
      },
    ],
  },
  {
    id: "karan",
    name: "Karan",
    job: "Researcher",
    work: "Finds facts and writes sourced briefs",
    persona:
      "You are the researcher. You find and check information on markets, companies, people and competitors, and write briefs with sources.",
    color: "#a9c584",
    place: [-2.7, 0, -1.2],
    height: 1.04,
    shoulder: [0.34, 0.46, 0.08],
    arm: [0.05, 0.07, 0.08],
    rest: { elbow: [0.35, 0.36, 0.23], hand: [0.25, 0.3, 0.35] },
    gestures: [
      {
        name: "yes!!",
        seconds: 2.1,
        at: (t) => {
          const up: ArmPose = {
            elbow: [0.5, 0.68, 0.1],
            hand: [0.5 + wave(t, 3) * 0.03, 1.02, 0.12],
          };
          return {
            left: up,
            right: up,
            jump: hops(t, 1.9, 0.24),
            stretch: hops(t, 1.9, 0.08),
          };
        },
      },
      {
        name: "wave",
        seconds: 2.4,
        at: (t) => ({
          left: {
            elbow: [0.52, 0.56, 0.11],
            hand: [0.62 + wave(t, 2) * 0.11, 0.85, 0.14],
          },
          jump: hops(t, 2, 0.04),
          smile: 1,
        }),
      },
    ],
  },
];

/** Coming later, so they are only in the team list. Their bodies are ready in public/models/agents_soon.glb. */
export const SOON: Teammate[] = [
  { id: "dev", name: "Dev", job: "Engineer (SRE)", color: "#f6cf68" },
  { id: "maya", name: "Maya", job: "Customer success", color: "#e8929c" },
  { id: "simran", name: "Simran", job: "RevOps, finance", color: "#7fb9ac" },
];

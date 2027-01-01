// How an agent holds itself while you are on a call with it: it looks up at you, listens, thinks and talks with its hands.
// Only sums of sines, no models and no animation files. Agent.tsx draws it.
import type { AgentLook } from "./agents";
import type { ArmPose, Point } from "./arm";

/** quiet: on the call, but nobody talks. listening: you talk. talking: you hear the agent. */
export type Mood = "quiet" | "listening" | "thinking" | "talking";

export type Bearing = {
  left: ArmPose;
  right: ArmPose;
  nod: number; // forward, in radians
  lean: number;
  /** 0: as always. 1: turned all the way to you */
  toYou: number;
};

export const atRest = ({ rest }: AgentLook): Bearing => ({
  left: rest,
  right: rest,
  nod: 0,
  lean: 0,
  toYou: 0,
});

const LOOK_UP = -0.17; // the camera is above them
const swing = (t: number, speed: number, from = 0) =>
  Math.sin(t * speed + from);

/** Where everything wants to be, `t` seconds on some clock that only goes forward. */
export function bearing(look: AgentLook, mood: Mood, t: number): Bearing {
  const { rest, shoulder } = look;
  const [x, y, z] = shoulder;
  const size = y / 0.74; // the shorter ones make smaller moves

  if (mood === "talking") {
    // two speeds that never meet, so it does not look like a loop; the hands take turns
    const arm = (from: number): ArmPose => {
      const up = 0.5 + 0.35 * swing(t, 4.1, from) + 0.15 * swing(t, 6.7, from);
      const out = swing(t, 2.3, from);
      return {
        elbow: [x + 0.17 * size, y - 0.16 * size, z + 0.2 * size],
        hand: [
          x + (0.14 + out * 0.1) * size,
          y + (up * 0.42 - 0.18) * size,
          z + (0.36 + out * 0.05) * size,
        ],
      };
    };
    return {
      left: arm(0),
      right: arm(2.4),
      nod: LOOK_UP + swing(t, 3.3) * 0.035,
      lean: swing(t, 1.7) * 0.045,
      toYou: 1,
    };
  }

  if (mood === "listening") {
    const sway = (from: number): ArmPose => ({
      elbow: rest.elbow,
      hand: [
        rest.hand[0] + (0.05 + swing(t, 2.1, from) * 0.05) * size,
        rest.hand[1] + (0.06 + swing(t, 3.2, from) * 0.06) * size,
        rest.hand[2],
      ],
    });
    return {
      left: sway(0),
      right: sway(1.9),
      nod: LOOK_UP + Math.max(0, swing(t, 3.6)) * 0.1, // "mhm"
      lean: 0.05 + swing(t, 0.9) * 0.03,
      toYou: 1,
    };
  }

  if (mood === "thinking") {
    const chin: Point = [0.17 * size, y - 0.1 * size, rest.hand[2]];
    return {
      left: rest,
      right: {
        elbow: [x + 0.04, y - 0.24 * size, z + 0.26 * size],
        hand: [chin[0], chin[1] + swing(t, 7) * 0.015, chin[2]],
      },
      nod: LOOK_UP,
      lean: -0.07 + swing(t, 1.6) * 0.02,
      toYou: 1,
    };
  }

  return { ...atRest(look), nod: LOOK_UP, toYou: 1 };
}

const mix = (a: Point, b: Point, k: number): Point => [
  a[0] + (b[0] - a[0]) * k,
  a[1] + (b[1] - a[1]) * k,
  a[2] + (b[2] - a[2]) * k,
];
export const mixPose = (
  a: ArmPose,
  b: ArmPose | undefined,
  k: number,
): ArmPose =>
  b ? { elbow: mix(a.elbow, b.elbow, k), hand: mix(a.hand, b.hand, k) } : a;

export const mixBearing = (a: Bearing, b: Bearing, k: number): Bearing => ({
  left: mixPose(a.left, b.left, k),
  right: mixPose(a.right, b.right, k),
  nod: a.nod + (b.nod - a.nod) * k,
  lean: a.lean + (b.lean - a.lean) * k,
  toYou: a.toYou + (b.toYou - a.toYou) * k,
});

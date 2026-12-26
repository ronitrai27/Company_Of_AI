// Who is on the hill, where they stand, and the numbers that describe one moment of their body.
// Sizes are in metres. Positions are for a wide screen and for a phone.
import { AGENTS, SOON } from "@/modules/office/agents";
import type { ArmSize, Point } from "@/modules/office/arm";
import { frame, halfView } from "./hill";

export type Name =
  | "rox"
  | "riya"
  | "sara"
  | "karan"
  | "dev"
  | "maya"
  | "simran";

/** Elbow and hand. `held`: this hand carries something, so it does not swing while walking. */
export type Arm = {
  ex: number;
  ey: number;
  ez: number;
  hx: number;
  hy: number;
  hz: number;
  held?: boolean;
};

export type Role = {
  id: Name;
  name: string;
  job: string;
  color: string;
  height: number;
  shoulder: Point;
  arm: ArmSize;
  rest: Arm;
};

/** GSAP changes these numbers, Actor.tsx draws them. */
export type Pose = {
  x: number;
  z: number;
  face: number; // 0 looks at us, positive turns to our right
  spin: number; // the turn when clicked
  shown: number;
  drop: number; // height while falling in at the start
  hop: number;
  jump: number; // the jump when clicked
  lean: number;
  nod: number;
  stretch: number;
  breath: number;
  blink: number;
  smile: number;
  sit: number;
  walk: number; // 0 stands, 1 walks
  step: number; // where in the step they are
  left: Arm;
  right: Arm;
};

const arm = (elbow: Point, hand: Point): Arm => ({
  ex: elbow[0],
  ey: elbow[1],
  ez: elbow[2],
  hx: hand[0],
  hy: hand[1],
  hz: hand[2],
});

// Dev, Maya and Simran are not in the office yet, so their arms are described here
const LATER: Record<
  string,
  Pick<Role, "height" | "shoulder" | "arm" | "rest">
> = {
  dev: {
    height: 1.5,
    shoulder: [0.46, 0.53, 0.1],
    arm: [0.065, 0.092, 0.105],
    rest: arm([0.6, 0.42, 0.16], [0.6, 0.28, 0.24]),
  },
  maya: {
    height: 1.11,
    shoulder: [0.47, 0.53, 0.1],
    arm: [0.065, 0.092, 0.105],
    rest: arm([0.5, 0.45, 0.3], [0.32, 0.4, 0.42]),
  },
  simran: {
    height: 1.16,
    shoulder: [0.45, 0.55, 0.1],
    arm: [0.062, 0.09, 0.1],
    rest: arm([0.56, 0.42, 0.18], [0.54, 0.3, 0.27]),
  },
};

export const ROLES = Object.fromEntries([
  ...AGENTS.map((a) => [a.id, { ...a, rest: arm(a.rest.elbow, a.rest.hand) }]),
  ...SOON.map((a) => [a.id, { ...a, ...LATER[a.id] }]),
]) as Record<Name, Role>;

export const NAMES = Object.keys(ROLES) as Name[];

/** x, z and the way they look. */
const WIDE: Record<Name, Point> = {
  karan: [-3.25, -2.6, 0.75],
  riya: [-0.35, -2.1, 0],
  rox: [2.45, -3.6, 0.85],
  sara: [4.05, -3.6, -0.85],
  maya: [-4.9, -5.2, 0.5],
  dev: [1.05, -0.7, 0.4],
  simran: [-1.4, -6.3, 0.5],
};
const PHONE: Record<Name, Point> = {
  karan: [-1.15, -1.5, 0.75],
  riya: [1.2, -1.7, 0],
  rox: [-0.75, -4.8, 0.85],
  sara: [0.75, -4.8, -0.85],
  maya: [-30, -5, 0], // no room for her
  dev: [0.4, 0, 0.4],
  simran: [2.1, -7.2, -0.5],
};

export const isPhone = (w: number, h: number) => w / frame(w, h).width < 0.6;

export function newPose(id: Name): Pose {
  const { rest } = ROLES[id];
  const pose: Pose = {
    x: 0,
    z: 0,
    face: 0,
    spin: 0,
    shown: 1,
    drop: 0,
    hop: 0,
    jump: 0,
    lean: 0,
    nod: 0,
    stretch: 0,
    breath: 0,
    blink: 0,
    smile: 0,
    sit: 0,
    walk: 0,
    step: 0,
    left: { ...rest },
    right: { ...rest },
  };
  if (id === "simran") {
    // the calculator is modelled in front of her, in her left hand
    pose.left = { ...arm([0.49, 0.45, 0.29], [0.4, 0.42, 0.46]), held: true };
  }
  if (id === "karan") {
    pose.sit = 1;
    pose.nod = 0.1;
    for (const side of [pose.left, pose.right])
      Object.assign(side, arm([0.34, 0.34, 0.26], [0.13, 0.27, 0.5]));
  }
  return pose;
}

/** Puts everyone on their spot for this screen size. */
export function place(poses: Record<Name, Pose>, w: number, h: number) {
  const spots = isPhone(w, h) ? PHONE : WIDE;
  for (const id of NAMES) {
    const [x, z, face] = spots[id];
    // a little closer together when the sides are cut off
    const room = isPhone(w, h) ? 1 : Math.min(1, w / frame(w, h).width);
    Object.assign(poses[id], { x: x * room, z, face });
  }
}

/** Just outside the picture at this depth. */
export const edge = (w: number, h: number, z: number) =>
  halfView(w, h, z) + 0.9;

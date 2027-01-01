// Who sits where in the meeting room, and where everyone is at each moment of walking in or out.
// Only maths: MeetingTeam.tsx runs the clock, Agent.tsx draws. Must match infra/blender/build_meeting.py.
import { CatmullRomCurve3, Vector3 } from "three";
import type { AgentId } from "./agents";

const SPEED = 2; // metres a second
const HOP = 0.55; // seconds to jump onto the chair, or off it
const APART = 0.95; // seconds between two agents
const DOOR = 0.6; // seconds the door needs
const WAIT = 0.25; // seconds the first one gives the door before walking in
const PAST_DOOR = 1.75; // seconds until someone who came in is clear of the door
const SEAT_Y = 0.5;
const STEP = 0.42; // metres

/** `turn` 0 looks at the camera's side of the room. `path`: from the door to beside the chair, [x, z]. */
type Seat = {
  at: [number, number];
  turn: number;
  path: [number, number][];
};

// out of sight behind the wall, through the door, into the room
const DOORWAY: [number, number][] = [
  [1.5, -3.58],
  [2.6, -3.58],
  [2.9, -3.05],
  [2.7, -2.2],
];

const SEATS: Record<AgentId, Seat> = {
  rox: { at: [0, -0.96], turn: 0, path: [[0.65, -1.9]] },
  riya: { at: [-1.3, -0.96], turn: 0, path: [[-0.65, -1.9]] },
  sara: { at: [1.3, -0.96], turn: 0, path: [[1.95, -1.9]] },
  karan: {
    at: [-2.66, 0.35],
    turn: Math.PI / 2,
    path: [
      [-1.6, -1.95],
      [-2.6, -1.5],
      [-2.75, -0.75],
    ],
  },
};

const line = (points: [number, number][]) =>
  new CatmullRomCurve3(
    points.map(([x, z]) => new Vector3(x, 0, z)),
    false,
    "centripetal",
  );
const WALKS = Object.fromEntries(
  Object.entries(SEATS).map(([id, seat]) => {
    const curve = line([...DOORWAY, ...seat.path]);
    return [id, { curve, seconds: curve.getLength() / SPEED }];
  }),
) as Record<AgentId, { curve: CatmullRomCurve3; seconds: number }>;

/** The longest walk first when coming in, the shortest first when going out: nobody has to wait or pass. */
export function queue(ids: AgentId[], going: "in" | "out"): AgentId[] {
  const near = [...ids].sort((a, b) => WALKS[a].seconds - WALKS[b].seconds);
  return going === "out" ? near : near.reverse();
}

/** Seconds from the click until everyone sits, or until everyone is gone and the door is shut. */
export function lengthOf(line: AgentId[], going: "in" | "out") {
  const last = Math.max(
    ...line.map((id, i) => i * APART + WALKS[id].seconds + HOP),
  );
  const seated = WAIT + last;
  const shut = DOOR + (line.length - 1) * APART + PAST_DOOR;
  return going === "in" ? Math.max(seated, shut) : last + DOOR;
}

const within = (t: number) => Math.min(1, Math.max(0, t));
const smooth = (t: number) => t * t * (3 - 2 * t);

/** How far the door is open, 0 to 1. */
export function doorAt(t: number, line: AgentId[], going: "in" | "out") {
  const shut = lengthOf(line, going) - DOOR;
  const from =
    going === "in"
      ? Math.min(shut, (line.length - 1) * APART + PAST_DOOR)
      : shut;
  return smooth(within(t / DOOR)) * (1 - smooth(within((t - from) / DOOR)));
}

export type Pose = {
  x: number;
  y: number;
  z: number;
  turn: number;
  /** tilt to the side */
  sway: number;
  /** how far each foot is ahead, and off the ground */
  feet: { ahead: number; up: number }[];
  /** the right hand at the whiteboard: how far it is up there, 0 to 1, and where in its stroke */
  writing?: { reach: number; stroke: number } | 0;
};

const [spot, ahead] = [new Vector3(), new Vector3()];

/** Where `id`, number `place` in the queue, is `t` seconds after the click. null: not in the room. */
export function poseAt(
  id: AgentId,
  place: number,
  t: number,
  going: "in" | "out",
): Pose | null {
  const { curve, seconds } = WALKS[id];
  const { at, turn } = SEATS[id];
  // going out is coming in, played backwards and turned around
  const since = t - place * APART;
  const done = going === "in" ? since - WAIT : seconds + HOP - since;
  if (done < 0) return null;

  const walked = within(done / seconds);
  const hop = smooth(within((done - seconds) / HOP));
  curve.getPointAt(walked, spot);
  curve.getTangentAt(walked, ahead);
  const way = going === "in" ? 1 : -1;
  const walking = Math.atan2(ahead.x * way, ahead.z * way);
  // the short way round
  const more = Math.atan2(Math.sin(turn - walking), Math.cos(turn - walking));

  const step = hop ? 0 : ((walked * seconds * SPEED) / STEP) * Math.PI * way;
  const foot = (phase: number) => ({
    ahead: hop ? 0.1 * hop : Math.sin(phase) * 0.15,
    up: hop ? 0 : Math.max(0, Math.cos(phase)) * 0.1,
  });
  return {
    x: spot.x + (at[0] - spot.x) * hop,
    y:
      SEAT_Y * hop +
      1.9 * hop * (1 - hop) +
      (hop ? 0 : Math.abs(Math.sin(step)) * 0.04),
    z: spot.z + (at[1] - spot.z) * hop,
    turn: walking + more * hop,
    sway: Math.sin(step) * 0.07,
    feet: [foot(step), foot(step + Math.PI)],
  };
}

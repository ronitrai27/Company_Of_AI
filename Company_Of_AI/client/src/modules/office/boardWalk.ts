// The Manager's way to the whiteboard and back, and where he is at each moment of it.
// Only maths: Manager.tsx runs the clock, Agent.tsx draws. Must match infra/blender/build_office.py.
import { CatmullRomCurve3, Vector3 } from "three";
import type { Pose } from "./meeting.ts";

/** To write a card, or only to read what is there. While he reads, somebody waits for the answer, so he hurries. */
export type Errand = "write" | "read";
const SPEED = { write: 2.2, read: 3.2 }; // metres a second
const STEP = 0.42; // metres
const TURN = 0.3; // seconds to turn around
const STAY = { write: 1.8, read: 2 }; // seconds at the board

/** From his place, through the door in the glass, to the right end of the whiteboard, where he hides none of it. */
const WAY: [number, number][] = [
  [7.55, -1.9],
  [6.2, -1.78],
  [5.2, -1.86], // the door: posts at -1.44 and -2.28
  [3.9, -2.3],
  [2.2, -3.1],
  [1.25, -3.95],
];
const curve = new CatmullRomCurve3(
  WAY.map(([x, z]) => new Vector3(x, 0, z)),
  false,
  "centripetal",
);
const metres = curve.getLength();
const walkOf = (errand: Errand) => metres / SPEED[errand];
const AT_BOARD = -Math.PI + 0.45; // his back to us, turned a little towards what he writes

/** When the card is on the wall: he has written most of it. */
export const WRITTEN = walkOf("write") + TURN + STAY.write * 0.7;
export const lengthOf = (errand: Errand) =>
  2 * walkOf(errand) + STAY[errand] + 3 * TURN;

const within = (t: number) => Math.min(1, Math.max(0, t));
const smooth = (t: number) => t * t * (3 - 2 * t);
/** From one direction to another, the short way round. */
const between = (a: number, b: number, k: number) =>
  a + Math.atan2(Math.sin(b - a), Math.cos(b - a)) * k;

const [spot, ahead] = [new Vector3(), new Vector3()];
const still = [
  { ahead: 0, up: 0 },
  { ahead: 0, up: 0 },
];

/** Where he is `t` seconds after he set off. `home`: how he stands at his place, facing you. */
export function boardPose(t: number, home: number, errand: Errand): Pose {
  const [walk, stay] = [walkOf(errand), STAY[errand]];
  const back = t - (walk + TURN + stay); // seconds since he turned away from the board
  const leaving = back > 0;
  const walked = leaving ? 1 - within((back - TURN) / walk) : within(t / walk);
  curve.getPointAt(walked, spot);
  curve.getTangentAt(walked, ahead);
  const way = leaving ? -1 : 1;
  const walking = Math.atan2(ahead.x * way, ahead.z * way);

  const moving = walked > 0 && walked < 1;
  let turn = walking;
  if (!leaving) {
    turn = between(home, turn, smooth(within(t / TURN)));
    turn = between(turn, AT_BOARD, smooth(within((t - walk) / TURN)));
  } else {
    turn = between(AT_BOARD, turn, smooth(within(back / TURN)));
    turn = between(turn, home, smooth(within((back - TURN - walk) / TURN)));
  }
  const step = ((walked * metres) / STEP) * Math.PI * way;
  const foot = (phase: number) => ({
    ahead: Math.sin(phase) * 0.15,
    up: Math.max(0, Math.cos(phase)) * 0.1,
  });
  const there = t - walk - TURN; // seconds he has stood in front of it
  const reach =
    smooth(within(there / TURN)) * smooth(within((stay - there) / TURN));
  // reading goes from line to line
  if (errand === "read") turn += Math.sin(there * 4) * 0.16 * reach;
  return {
    x: spot.x,
    y: moving ? Math.abs(Math.sin(step)) * 0.04 : 0,
    z: spot.z,
    turn,
    sway: moving ? Math.sin(step) * 0.07 : 0,
    feet: moving ? [foot(step), foot(step + Math.PI)] : still,
    writing: errand === "write" ? reach && { reach, stroke: there * 9 } : 0,
  };
}

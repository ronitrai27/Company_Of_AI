// The Researcher's way to the Vault with a file in his hands, and back without it. Only maths: Researcher.tsx runs the
// clock, Agent.tsx draws. Must match infra/blender/build_office.py.
import { DOOR_TIME } from "@/modules/vault/store";
import type { Pose } from "./meeting";
import { smooth, TURN, walkTo, within } from "./walk";

const SPEED = 2.2; // metres a second

/** From his place, behind the big desk, to the left of the Vault, where he hides none of its doors. */
const way = walkTo(
  [
    [-2.7, -1.2],
    [-1.3, -2],
    [1.2, -2.35],
    [3, -2.75],
    [3.72, -3.35],
  ],
  Math.PI - 0.72, // towards the Vault
);
const WALK = way.metres / SPEED;

/** When he stands in front of it: now the doors open. */
export const ARRIVED = WALK + TURN;
const PUT_IN = DOOR_TIME + 0.35; // the doors are open, and the file goes in
const STAY = 2 * DOOR_TIME + 0.8; // until they are shut again
export const LENGTH = 2 * WALK + STAY + 3 * TURN;

/** From the Manager's room, through the door in the glass, to the same spot. */
const managerWay = walkTo(
  [
    [7.55, -1.9],
    [6.2, -1.78],
    [5.2, -1.86],
    [4.4, -2.5],
    [3.72, -3.35],
  ],
  Math.PI - 0.72,
);
const MANAGER_WALK = managerWay.metres / SPEED;

/** The Manager goes to fetch a file: the same doors, but he comes back with it. */
export const FETCH_ARRIVED = MANAGER_WALK + TURN;
export const FETCH_LENGTH = 2 * MANAGER_WALK + STAY + 3 * TURN;

export function fetchPose(t: number, home: number): Pose {
  const there = t - FETCH_ARRIVED;
  const reach =
    smooth(within((there - DOOR_TIME + 0.2) / 0.4)) *
    smooth(within((FETCH_LENGTH - t) / 0.4));
  return {
    ...managerWay.poseAt(t, home, MANAGER_WALK, STAY),
    carrying:
      there > DOOR_TIME - 0.2 ? { reach, file: there >= PUT_IN } : undefined,
  };
}

/** Where he is `t` seconds after he set off. `home`: how he stands at his place, facing you. */
export function vaultPose(t: number, home: number): Pose {
  const there = t - ARRIVED;
  const reach =
    smooth(within((there - DOOR_TIME + 0.2) / 0.4)) *
    smooth(within((PUT_IN + 0.5 - there) / 0.4));
  return {
    ...way.poseAt(t, home, WALK, STAY),
    carrying:
      there < PUT_IN + 0.5 ? { reach, file: there < PUT_IN } : undefined,
  };
}

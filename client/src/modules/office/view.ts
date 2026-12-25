// Where the camera stands and how close it gets, worked out from the shape of the room.
import { Vector3 } from "three";

export type RoomId = "office" | "meeting";

/** `floor`: the corners [x, z]. `leftWall` / `rightWall`: front ends of the side wall we see from each angle. */
type Shape = {
  floor: [number, number][];
  back: [number, number][];
  leftWall: [number, number][];
  rightWall: [number, number][];
};

const H = 5.35; // half the office floor, walls included
const MGR = { x: 9.55, z: -0.75 }; // front corner of the manager's glass room

export const ROOMS: Record<RoomId, { name: string; shape: Shape }> = {
  office: {
    name: "Workspace Area",
    shape: {
      floor: [
        [-H, -H],
        [-H, H],
        [H, H],
        [MGR.x, MGR.z],
        [MGR.x, -H],
      ],
      back: [
        [-H, -H],
        [MGR.x, -H],
      ],
      leftWall: [[-H, H]],
      rightWall: [
        [H, H],
        [MGR.x, MGR.z],
      ],
    },
  },
  meeting: {
    name: "Meeting Room",
    shape: {
      floor: [
        [-4.15, -3.35],
        [-4.15, 3.35],
        [4.15, 3.35],
        [4.15, -3.35],
      ],
      back: [
        [-4.15, -3.35],
        [4.15, -3.35],
      ],
      leftWall: [[-4.15, 3.35]],
      rightWall: [[4.15, 3.35]],
    },
  },
};

const FLOOR_Y = -0.35;
const WALL_Y = 3.25;
const RADIUS = 40;

// Normal: from the corner, the classic isometric look. Full: straight from the front, and lower.
const NORMAL = { turn: Math.PI / 4, height: 0.58 };
const FULL = { turn: 0, height: 0.5 };
const MARGIN = 20; // pixels of air around the room

export const BAR = 76; // pixels at the bottom kept free for ViewControls

/** az, el: camera angles. x, y: middle of the room as seen on screen, in metres. fit: pixels per metre. */
export type View = {
  az: number;
  el: number;
  x: number;
  y: number;
  fit: number;
};

/** The view that shows `room` well in a window of this size. `angle` 0: from the right, 1: from the left. */
export function viewOf(
  room: RoomId,
  angle: number,
  full: boolean,
  size: { width: number; height: number },
): View {
  const { turn, height: el } = full ? FULL : NORMAL;
  const az = angle === 0 ? turn : -turn;
  const { right, up } = axes(az, el);

  const { floor, back, leftWall, rightWall } = ROOMS[room].shape;
  const points = [
    ...floor.map(([x, z]) => new Vector3(x, FLOOR_Y, z)),
    ...[...back, ...(angle === 0 ? leftWall : rightWall)].map(
      ([x, z]) => new Vector3(x, WALL_Y, z),
    ),
  ];
  const xs = points.map((p) => p.dot(right));
  const ys = points.map((p) => p.dot(up));
  const [x0, x1, y0, y1] = [
    Math.min(...xs),
    Math.max(...xs),
    Math.min(...ys),
    Math.max(...ys),
  ];

  // the whole room always fits, with a little air around it and the bar below it
  const fit = Math.min(
    (size.width - 2 * MARGIN) / (x1 - x0),
    (size.height - BAR - 2 * MARGIN) / (y1 - y0),
  );
  return { az, el, x: (x0 + x1) / 2, y: (y0 + y1) / 2, fit };
}

/** Which way "right" and "up" on screen point in the room, and which way the camera is. */
function axes(az: number, el: number) {
  const [sa, ca, se, ce] = [
    Math.sin(az),
    Math.cos(az),
    Math.sin(el),
    Math.cos(el),
  ];
  return {
    right: new Vector3(ca, 0, -sa),
    up: new Vector3(-se * sa, ce, -se * ca),
    back: new Vector3(ce * sa, se, ce * ca),
  };
}

const DIALOG = { width: 336 + 16, bottom: 440 }; // the space DecorDialog takes, top right
const ROOM_FOR_IT = 90; // half the width of a thing we change

/** How many pixels the room must move left so this point is not under the dialog. 0 if it is already free. */
export function moveAside(
  point: [number, number, number],
  { az, el, x, y, fit }: View,
  size: { width: number; height: number },
) {
  const { right, up } = axes(az, el);
  const p = new Vector3(...point);
  const left = size.width / 2 + (p.dot(right) - x) * fit;
  const top = size.height / 2 - BAR / 2 - (p.dot(up) - y) * fit;
  if (top > DIALOG.bottom) return 0;
  return Math.max(0, left + ROOM_FOR_IT - (size.width - DIALOG.width));
}

/** Camera position and the point it looks at. */
export function placeCamera({ az, el, x, y }: View) {
  const { right, up, back } = axes(az, el);
  const target = right.multiplyScalar(x).addScaledVector(up, y);
  return {
    target,
    position: target.clone().addScaledVector(back, RADIUS),
  };
}

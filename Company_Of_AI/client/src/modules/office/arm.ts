// Soft arms without a skeleton. An arm is a round tube bent through shoulder, elbow and hand, so a pose is
// only "where is the hand, where is the elbow", and a hand can reach anything in the room.
import { BufferAttribute, BufferGeometry, Vector3 } from "three";

export type Point = [number, number, number];
/** x is how far out from the middle of the body, for both sides. */
export type ArmPose = { elbow: Point; hand: Point };
/** Thickness at the shoulder, elbow and hand. */
export type ArmSize = [number, number, number];

const SEGMENTS = 14; // corners around the tube
const STEPS = 14; // rings from shoulder to hand
const CAP = 5; // rings that close each end into a half ball
const RINGS = STEPS + 1 + 2 * CAP;

/** How the points are stored: ring after ring, from shoulder to hand (feathers.ts sits on them). */
export const ARM_CORNERS = SEGMENTS;
export const ARM_VERTICES = RINGS * SEGMENTS;

export function armGeometry() {
  const geometry = new BufferGeometry();
  const count = RINGS * SEGMENTS;
  geometry.setAttribute(
    "position",
    new BufferAttribute(new Float32Array(count * 3), 3),
  );
  const index: number[] = [];
  for (let ring = 0; ring < RINGS - 1; ring++) {
    for (let k = 0; k < SEGMENTS; k++) {
      const a = ring * SEGMENTS + k;
      const b = ring * SEGMENTS + ((k + 1) % SEGMENTS);
      index.push(a, b, a + SEGMENTS, b, b + SEGMENTS, a + SEGMENTS);
    }
  }
  geometry.setIndex(index);
  return geometry;
}

const [s, e, h] = [new Vector3(), new Vector3(), new Vector3()];
const [center, ahead, side, up, corner] = [
  new Vector3(),
  new Vector3(),
  new Vector3(),
  new Vector3(),
  new Vector3(),
];

/** Bends the arm into a pose. `left` is +1 for the agent's left arm and -1 for the right one. */
export function bendArm(
  geometry: BufferGeometry,
  left: 1 | -1,
  shoulder: Point,
  { elbow, hand }: ArmPose,
  [r0, r1, r2]: ArmSize,
) {
  s.set(shoulder[0] * left, shoulder[1], shoulder[2]);
  h.set(hand[0] * left, hand[1], hand[2]);
  // the curve passes through the elbow at its middle
  e.set(elbow[0] * left, elbow[1], elbow[2]).multiplyScalar(2);
  e.addScaledVector(s, -0.5).addScaledVector(h, -0.5);

  const position = geometry.getAttribute("position") as BufferAttribute;
  side.set(0, 0, 1);
  for (let ring = 0; ring < RINGS; ring++) {
    const t = Math.min(1, Math.max(0, (ring - CAP) / STEPS));
    const u = 1 - t;
    center.set(0, 0, 0);
    center.addScaledVector(s, u * u).addScaledVector(e, 2 * u * t);
    center.addScaledVector(h, t * t);
    ahead.set(0, 0, 0).addScaledVector(s, -u);
    ahead.addScaledVector(e, u - t).addScaledVector(h, t);
    ahead.normalize();
    // carry `side` along from ring to ring, so the tube does not twist
    side.addScaledVector(ahead, -side.dot(ahead)).normalize();
    up.crossVectors(ahead, side);

    let r = u * u * r0 + 2 * u * t * (2 * r1 - (r0 + r2) / 2) + t * t * r2;
    const past = ring < CAP ? ring - CAP : Math.max(0, ring - CAP - STEPS);
    const angle = ((past / CAP) * Math.PI) / 2;
    center.addScaledVector(ahead, Math.sin(angle) * r);
    r *= Math.max(Math.cos(angle), 0.001);

    for (let k = 0; k < SEGMENTS; k++) {
      const a = (k / SEGMENTS) * Math.PI * 2;
      corner.copy(center).addScaledVector(side, Math.cos(a) * r);
      corner.addScaledVector(up, Math.sin(a) * r);
      position.setXYZ(ring * SEGMENTS + k, corner.x, corner.y, corner.z);
    }
  }
  position.needsUpdate = true;
  geometry.computeVertexNormals();
  geometry.computeBoundingSphere();
}

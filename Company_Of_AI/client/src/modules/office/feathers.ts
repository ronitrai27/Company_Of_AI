// Tiny soft feathers on an agent, so the body looks like down and not like smooth plastic.
// All feathers of one agent are one InstancedMesh: one draw call, two triangles each. They are placed once, when
// the agent appears; only the ones on the arms move, and only while an arm moves.
import {
  type BufferAttribute,
  type BufferGeometry,
  Color,
  DataTexture,
  InstancedMesh,
  LinearFilter,
  LinearMipmapLinearFilter,
  Matrix4,
  type Mesh,
  MeshStandardMaterial,
  PlaneGeometry,
  SRGBColorSpace,
  Vector3,
} from "three";
import { ARM_CORNERS, ARM_VERTICES } from "./arm";

const LENGTH = 0.075; // metres
const WIDTH = 0.054;
const GAP = 0.046; // between two feathers on the body
const LIFT = 0.2; // how far the tip stands off the skin, in radians
const CLEAR = 0.045; // no feathers this close to the eyes, tie, glasses, ...
const ARM_STEP = 5; // every 5th corner of the arm has a feather

/** The same "random" numbers every time, so an agent never looks different after a reload. */
function dice(seed: number) {
  let s = seed;
  return () => {
    s = (s * 16807) % 2147483647;
    return s / 2147483647;
  };
}

/** One feather: root at 0, tip at -y. Its normals point off the skin, so it is lit like the body under it. */
const card = new PlaneGeometry(WIDTH, LENGTH).translate(0, -LENGTH / 2, 0);

let picture: DataTexture | null = null;
/** A small downy feather made of fine hairs, painted once and shared by everyone. */
function featherPicture() {
  if (picture) return picture;
  const canvas = document.createElement("canvas");
  canvas.width = 96;
  canvas.height = 128;
  const c = canvas.getContext("2d");
  let pixels = new Uint8ClampedArray(96 * 128 * 4);
  if (c) {
    const random = dice(7);
    c.lineCap = "round";
    for (let i = 0; i < 150; i++) {
      const spread = random() * 2 - 1; // -1 left edge, 1 right edge
      const long = (0.62 + random() * 0.36) * (1 - spread * spread * 0.42);
      const shade = 236 + Math.round(random() * 19);
      c.strokeStyle = `rgb(${shade},${shade},${shade})`;
      c.lineWidth = 1.6 + random() * 1.6;
      c.beginPath();
      c.moveTo(48 + spread * 15, 3);
      c.quadraticCurveTo(48 + spread * 40, 45, 48 + spread * 36, 124 * long);
      c.stroke();
    }
    pixels = c.getImageData(0, 0, 96, 128).data;
    // empty pixels are black, and from far away that would give every feather a dark edge
    for (let i = 0; i < pixels.length; i += 4)
      if (pixels[i + 3] < 255) pixels.fill(245, i, i + 3);
  }
  picture = new DataTexture(pixels, 96, 128);
  picture.flipY = true;
  picture.generateMipmaps = true;
  picture.magFilter = LinearFilter;
  picture.minFilter = LinearMipmapLinearFilter;
  picture.colorSpace = SRGBColorSpace;
  picture.anisotropy = 4;
  picture.needsUpdate = true;
  return picture;
}

function featherMaterial(color: Color) {
  const material = new MeshStandardMaterial({
    color,
    map: featherPicture(),
    alphaTest: 0.35,
    roughness: 1,
    side: 2,
  });
  // the back of a feather is lit like its front: otherwise the outline gets dark specks
  material.onBeforeCompile = (shader) => {
    shader.fragmentShader = shader.fragmentShader.replace(
      "#include <normal_fragment_begin>",
      "vec3 normal = normalize( vNormal ); vec3 nonPerturbedNormal = normal;",
    );
  };
  return material;
}

type Spot = { at: Vector3; normal: Vector3; size: number; turn: number };

/** Evenly spread places on the skin, away from everything in `keepClear`. */
function spotsOn(body: Mesh, keepClear: Mesh[]): Spot[] {
  const random = dice(41);
  const position = body.geometry.getAttribute("position") as BufferAttribute;
  const normals = body.geometry.getAttribute("normal") as BufferAttribute;
  const index = body.geometry.index;
  if (!index) return [];
  const [a, b, c] = [new Vector3(), new Vector3(), new Vector3()];

  // big triangles must get more feathers than small ones
  const upTo: number[] = [];
  let area = 0;
  for (let i = 0; i < index.count; i += 3) {
    a.fromBufferAttribute(position, index.getX(i));
    b.fromBufferAttribute(position, index.getX(i + 1)).sub(a);
    c.fromBufferAttribute(position, index.getX(i + 2)).sub(a);
    area += b.cross(c).length() / 2;
    upTo.push(area);
  }

  // a grid of what is taken, so each try only looks at its neighbours
  const cells = new Map<string, Vector3[]>();
  const cell = (n: number, size: number) => Math.floor(n / size);
  const near = (grid: Map<string, Vector3[]>, p: Vector3, gap: number) => {
    const [x, y, z] = [cell(p.x, gap), cell(p.y, gap), cell(p.z, gap)];
    for (let i = -1; i < 2; i++)
      for (let j = -1; j < 2; j++)
        for (let k = -1; k < 2; k++)
          for (const q of grid.get(`${x + i},${y + j},${z + k}`) ?? [])
            if (q.distanceToSquared(p) < gap * gap) return true;
    return false;
  };
  const put = (grid: Map<string, Vector3[]>, p: Vector3, gap: number) => {
    const key = `${cell(p.x, gap)},${cell(p.y, gap)},${cell(p.z, gap)}`;
    grid.set(key, [...(grid.get(key) ?? []), p]);
  };
  const blocked = new Map<string, Vector3[]>();
  for (const mesh of keepClear) {
    const points = mesh.geometry.getAttribute("position") as BufferAttribute;
    for (let i = 0; i < points.count; i++) {
      const p = new Vector3().fromBufferAttribute(points, i);
      put(blocked, p.add(mesh.position), CLEAR);
    }
  }

  const spots: Spot[] = [];
  const tries = Math.round((area / (GAP * GAP)) * 6);
  for (let n = 0; n < tries; n++) {
    const target = random() * area;
    let [low, high] = [0, upTo.length - 1];
    while (low < high) {
      const middle = (low + high) >> 1;
      if (upTo[middle] < target) low = middle + 1;
      else high = middle;
    }
    const corners = [0, 1, 2].map((k) => index.getX(low * 3 + k));
    let [u, v] = [random(), random()];
    if (u + v > 1) [u, v] = [1 - u, 1 - v];
    const weights = [1 - u - v, u, v];
    const at = new Vector3();
    const normal = new Vector3();
    corners.forEach((corner, k) => {
      at.addScaledVector(a.fromBufferAttribute(position, corner), weights[k]);
      normal.addScaledVector(
        a.fromBufferAttribute(normals, corner),
        weights[k],
      );
    });
    at.add(body.position);
    if (near(cells, at, GAP) || near(blocked, at, CLEAR)) continue;
    // a feather hangs down, so its tip must not cover an eye either
    if (near(blocked, a.copy(at).addScaledVector(DOWN, LENGTH), CLEAR))
      continue;
    put(cells, at, GAP);
    spots.push({
      at,
      normal: normal.normalize(),
      size: 0.8 + random() * 0.4,
      turn: (random() - 0.5) * 0.7,
    });
  }
  return spots;
}

const [x, y, z] = [new Vector3(), new Vector3(), new Vector3()];
const matrix = new Matrix4();
const DOWN = new Vector3(0, -1, 0);

/** Lays a feather on the skin: root at `at`, tip towards `along`, a little off the surface. */
function lay({ at, normal, size, turn }: Spot, along: Vector3) {
  z.copy(normal);
  y.copy(along).addScaledVector(z, -along.dot(z));
  if (y.lengthSq() < 1e-6) y.set(0, 0, 1); // the very top of the head
  y.normalize().applyAxisAngle(z, turn);
  y.addScaledVector(z, Math.tan(LIFT)).normalize().negate(); // the tip is at -y
  x.crossVectors(y, z).normalize();
  z.crossVectors(x, y);
  return matrix.makeBasis(x, y, z).setPosition(at).scale(scale.setScalar(size));
}
const scale = new Vector3();

export type Feathers = {
  mesh: InstancedMesh;
  /** call it after the arms were bent */
  follow: (arms: BufferGeometry[]) => void;
  dispose: () => void;
};

export function growFeathers(
  color: Color,
  body: Mesh,
  keepClear: Mesh[],
): Feathers {
  const spots = spotsOn(body, keepClear);
  const perArm = Math.floor((ARM_VERTICES - ARM_CORNERS) / ARM_STEP);
  const material = featherMaterial(color);
  const mesh = new InstancedMesh(card, material, spots.length + perArm * 2);
  mesh.raycast = () => {}; // clicks are for the body under it
  mesh.frustumCulled = false; // its arms move, its box does not

  const random = dice(99);
  const shade = new Color();
  for (let i = 0; i < mesh.count; i++)
    mesh.setColorAt(i, shade.setScalar(0.965 + random() * 0.07));
  spots.forEach((spot, i) => {
    mesh.setMatrixAt(i, lay(spot, DOWN));
  });

  const onArm: Spot = {
    at: new Vector3(),
    normal: new Vector3(),
    size: 0.7,
    turn: 0,
  };
  const along = new Vector3();
  const follow = (arms: BufferGeometry[]) => {
    arms.forEach((arm, side) => {
      const position = arm.getAttribute("position") as BufferAttribute;
      const normal = arm.getAttribute("normal") as BufferAttribute;
      for (let i = 0; i < perArm; i++) {
        const corner = i * ARM_STEP;
        onArm.at.fromBufferAttribute(position, corner);
        onArm.normal.fromBufferAttribute(normal, corner);
        along.fromBufferAttribute(position, corner + ARM_CORNERS); // same corner, one ring towards the hand
        along.sub(onArm.at);
        mesh.setMatrixAt(
          spots.length + side * perArm + i,
          lay(onArm, along.normalize()),
        );
      }
    });
    mesh.instanceMatrix.needsUpdate = true;
  };

  return {
    mesh,
    follow,
    dispose: () => {
      mesh.dispose();
      material.dispose();
    },
  };
}

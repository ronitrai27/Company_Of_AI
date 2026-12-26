"use client";

// The living part of the hero: the hill with wind in the grass, and the agents on it. The hill is one
// picture with its light baked in (infra/blender/build_landing_scene.py); only the agents are real 3D.
import { useGLTF } from "@react-three/drei";
import { Canvas, useFrame, useLoader, useThree } from "@react-three/fiber";
import gsap from "gsap";
import {
  Suspense,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  BufferGeometry,
  Float32BufferAttribute,
  type Group,
  LinearFilter,
  type Mesh,
  type PerspectiveCamera,
  SRGBColorSpace,
  TextureLoader,
  Vector3,
} from "three";
import { Actor } from "./Actor";
import { play, type Say, type Wings } from "./acts";
import {
  edge,
  NAMES,
  type Name,
  newPose,
  type Pose,
  place,
  ROLES,
} from "./cast";
import styles from "./hero.module.css";
import { BACK, EYE, FOV, frame, ground, HORIZON } from "./hill";

export default function Meadow({ onReady }: { onReady: () => void }) {
  return (
    <Canvas
      style={{ position: "absolute", inset: 0 }}
      flat
      dpr={[1, 1.5]}
      gl={{ antialias: true, alpha: true }}
      camera={{
        manual: true,
        position: [0, EYE, BACK],
        rotation: [0, 0, 0],
        near: 1,
        far: 60,
      }}
    >
      <Lens />
      {/* the same sun as in the picture: warm, from the left, with green light coming back from the grass */}
      <hemisphereLight args={["#d9ecff", "#9cc458", 2.1]} />
      <directionalLight position={[-6, 6, 4]} intensity={2.3} color="#fff1d6" />
      <Suspense fallback={null}>
        <Scene onReady={onReady} />
      </Suspense>
    </Canvas>
  );
}

/** Looks through the same lens as the picture, at the part of it that is on screen. */
function Lens() {
  const camera = useThree((s) => s.camera) as PerspectiveCamera;
  const { width: w, height: h } = useThree((s) => s.size);
  const invalidate = useThree((s) => s.invalidate);
  useLayoutEffect(() => {
    const { width, height, left, top } = frame(w, h);
    camera.fov = FOV;
    camera.setViewOffset(
      width,
      height,
      -left,
      -top - (HORIZON - 0.5) * height,
      w,
      h,
    );
    invalidate();
  }, [camera, w, h, invalidate]);
  return null;
}

function Scene({ onReady }: { onReady: () => void }) {
  const { width: w, height: h } = useThree((s) => s.size);
  const poses = useMemo(
    () =>
      Object.fromEntries(NAMES.map((id) => [id, newPose(id)])) as Record<
        Name,
        Pose
      >,
    [],
  );
  const wings = useMemo<Wings>(() => ({ x: -100, y: 0, z: 0 }), []);
  const bubbles = useRef<Partial<Record<Name, HTMLDivElement>>>({});

  useEffect(() => onReady(), [onReady]);

  useEffect(() => {
    const mm = gsap.matchMedia();
    mm.add("(prefers-reduced-motion: no-preference)", () => {
      for (const id of NAMES) Object.assign(poses[id], newPose(id));
      place(poses, w, h);
      const say: Say = (who, line) => {
        const el = bubbles.current[who];
        if (!el) return;
        if (line) el.textContent = line;
        gsap.to(el, {
          scale: line ? 1 : 0,
          duration: line ? 0.45 : 0.2,
          ease: line ? "back.out(2.2)" : "power2.in",
          overwrite: true,
        });
      };
      play(poses, wings, say, w, h);
      return () => {
        for (const el of Object.values(bubbles.current))
          gsap.set(el, { scale: 0 });
      };
    });
    mm.add("(prefers-reduced-motion: reduce)", () => {
      for (const id of NAMES) Object.assign(poses[id], newPose(id));
      place(poses, w, h);
      // a still picture: Riya holds her hand up
      Object.assign(poses.riya.left, { ex: 0.5, ey: 0.74, hx: 0.6, hy: 1.02 });
      Object.assign(poses.riya, { smile: 1 });
    });
    return () => mm.revert();
  }, [poses, wings, w, h]);

  return (
    <>
      <Grassland />
      {NAMES.map((id) => (
        <Actor key={id} role={ROLES[id]} pose={poses[id]}>
          {id === "karan" && <Laptop />}
          {(id === "rox" || id === "sara") && (
            <Bubble
              height={ROLES[id].height + 0.32}
              hold={(el) => {
                bubbles.current[id] = el;
              }}
            />
          )}
        </Actor>
      ))}
      <Butterfly wings={wings} />
      <Tufts w={w} h={h} />
    </>
  );
}

const PICTURES = ["/landing/meadow.webp", "/landing/tufts.webp"];

function usePicture(i: 0 | 1) {
  const picture = useLoader(TextureLoader, PICTURES)[i];
  picture.colorSpace = SRGBColorSpace;
  picture.generateMipmaps = i === 1;
  if (i === 0) picture.minFilter = LinearFilter;
  return picture;
}

/** The hill's picture, far behind everyone. Gusts of wind push the near grass sideways and brighten it.
 * Not `transparent`, because three.js draws those last and the hill would cover the agents. */
function Grassland() {
  const map = usePicture(0);
  const uniforms = useMemo(
    () => ({ map: { value: map }, time: { value: 0 } }),
    [map],
  );
  useFrame(({ clock }) => {
    if (!calm()) uniforms.time.value = clock.elapsedTime;
  });
  const away = 40;
  const width = (away * 36) / 35;
  const height = (width * 9) / 16;
  return (
    <mesh
      position={[0, EYE + (HORIZON - 0.5) * height, BACK - away]}
      renderOrder={-1}
    >
      <planeGeometry args={[width, height]} />
      <shaderMaterial
        uniforms={uniforms}
        depthTest={false}
        depthWrite={false}
        vertexShader={`
          varying vec2 at;
          void main() {
            at = uv;
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }`}
        fragmentShader={`
          uniform sampler2D map;
          uniform float time;
          varying vec2 at;
          void main() {
            // 0 at the top of the hill, 1 at the bottom of the picture: near grass moves more
            float near = smoothstep(0.52, 0.0, at.y);
            float gust = sin(at.x * 9.0 + at.y * 16.0 - time * 1.3)
                       * sin(at.x * 3.7 - at.y * 7.0 - time * 0.7 + 1.0);
            float flutter = sin(at.x * 160.0 + at.y * 90.0 + time * 4.2);
            vec2 push = vec2(gust * 0.0022 + flutter * 0.00035, gust * 0.0006) * near;
            gl_FragColor = texture2D(map, at + push);
            gl_FragColor.rgb *= 1.0 + 0.07 * near * max(gust, 0.0);
            #include <colorspace_fragment>
            gl_FragColor.rgb *= gl_FragColor.a;
          }`}
      />
    </mesh>
  );
}

/** Grass in front of everyone's feet and along the two paths, all in one shape. */
function Tufts({ w, h }: { w: number; h: number }) {
  const map = usePicture(1);
  const geometry = useMemo(() => {
    const spots: [x: number, z: number, size: number][] = [];
    const poses = Object.fromEntries(
      NAMES.map((id) => [id, newPose(id)]),
    ) as Record<Name, Pose>;
    place(poses, w, h);
    for (const id of NAMES) {
      const { x, z } = poses[id];
      if (id === "dev" || id === "simran") {
        const far = edge(w, h, z);
        for (let at = -far; at < far; at += 0.62)
          spots.push([
            at + Math.sin(at * 9) * 0.2,
            z + 0.3 + Math.sin(at * 5) * 0.1,
            0.62 + Math.sin(at * 7) * 0.14,
          ]);
      } else {
        const wide = id === "maya" ? [-0.6, 0, 0.6, 1.2, 1.8] : [-0.22, 0.24];
        for (const dx of wide) spots.push([x + dx, z + 0.34 + dx * 0.04, 0.9]);
      }
    }
    spots.sort((a, b) => a[1] - b[1]); // far ones first

    const position: number[] = [];
    const uv: number[] = [];
    const index: number[] = [];
    spots.forEach(([x, z, size], i) => {
      const y = ground(x, z) - 0.05;
      const slope = (ground(x + 0.4, z) - ground(x - 0.4, z)) / 0.8;
      const third = i % 3;
      for (const [u, v] of [
        [0, 0],
        [1, 0],
        [1, 1],
        [0, 1],
      ]) {
        const dx = (u - 0.5) * 1.5;
        position.push(x + dx, y + v * 0.375 * size + dx * slope, z);
        uv.push((third + u) / 3, v);
      }
      const a = i * 4;
      index.push(a, a + 1, a + 2, a, a + 2, a + 3);
    });
    const shape = new BufferGeometry();
    shape.setAttribute("position", new Float32BufferAttribute(position, 3));
    shape.setAttribute("uv", new Float32BufferAttribute(uv, 2));
    shape.setIndex(index);
    return shape;
  }, [w, h]);
  useEffect(() => () => geometry.dispose(), [geometry]);

  const uniforms = useMemo(
    () => ({ map: { value: map }, time: { value: 0 } }),
    [map],
  );
  useFrame(({ clock }) => {
    if (!calm()) uniforms.time.value = clock.elapsedTime;
  });
  return (
    <mesh geometry={geometry} renderOrder={2} frustumCulled={false}>
      <shaderMaterial
        uniforms={uniforms}
        transparent
        depthWrite={false}
        vertexShader={`
          uniform float time;
          varying vec2 at;
          void main() {
            at = uv;
            vec3 p = position;
            p.x += uv.y * 0.05 * sin(time * 1.7 + position.x * 2.0 + position.z);
            gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
          }`}
        fragmentShader={`
          uniform sampler2D map;
          varying vec2 at;
          void main() {
            gl_FragColor = texture2D(map, at);
            // the roots melt into the hill's own grass
            gl_FragColor.a *= smoothstep(0.12, 0.6, at.y);
            gl_FragColor.rgb *= 1.25;
            #include <colorspace_fragment>
          }`}
      />
    </mesh>
  );
}

function Laptop() {
  return (
    <group position={[0, 0.17, 0.62]} rotation={[0.06, 0, 0]}>
      <mesh>
        <boxGeometry args={[0.52, 0.025, 0.34]} />
        <meshStandardMaterial color="#e9ecf2" roughness={0.45} />
      </mesh>
      <mesh position={[0, 0.0135, -0.03]} rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={[0.44, 0.18]} />
        <meshStandardMaterial color="#4a5164" />
      </mesh>
      <group position={[0, 0.01, 0.17]} rotation={[0.32, 0, 0]}>
        <mesh position={[0, 0.17, 0]}>
          <boxGeometry args={[0.52, 0.34, 0.018]} />
          <meshStandardMaterial color="#e9ecf2" roughness={0.45} />
        </mesh>
        <mesh position={[0, 0.172, -0.0095]} rotation={[0, Math.PI, 0]}>
          <planeGeometry args={[0.48, 0.295]} />
          <meshBasicMaterial color="#20315f" />
        </mesh>
        {[0.27, 0.22, 0.17, 0.12].map((y, i) => (
          <mesh
            key={y}
            position={[0.06 - i * 0.012, y, -0.0105]}
            rotation={[0, Math.PI, 0]}
          >
            <planeGeometry args={[0.3 - (i % 3) * 0.06, 0.02]} />
            <meshBasicMaterial color={i % 2 ? "#ffd36b" : "#9fc8ff"} />
          </mesh>
        ))}
        <mesh position={[0, 0.18, 0.0095]}>
          <circleGeometry args={[0.035, 24]} />
          <meshStandardMaterial color="#5a78ec" />
        </mesh>
      </group>
    </group>
  );
}

function Butterfly({ wings }: { wings: Wings }) {
  const root = useRef<Group>(null);
  const sides = useRef<(Mesh | null)[]>([]);
  useFrame(({ clock }) => {
    const t = clock.elapsedTime;
    root.current?.position.set(
      wings.x + Math.sin(t * 2.3) * 0.12,
      ground(wings.x, wings.z) + wings.y + Math.sin(t * 5.1) * 0.06,
      wings.z,
    );
    sides.current.forEach((wing, i) => {
      if (wing)
        wing.rotation.y = (i ? 1 : -1) * (0.25 + Math.abs(Math.sin(t * 13)));
    });
  });
  return (
    <group ref={root} rotation={[-0.35, 0.3, 0.25]}>
      {[1, -1].map((side, i) => (
        <group
          key={side}
          ref={(g) => {
            sides.current[i] = g as unknown as Mesh;
          }}
        >
          <mesh position={[side * 0.075, 0.045, 0]} scale={[0.075, 0.085, 1]}>
            <circleGeometry args={[1, 20]} />
            <meshBasicMaterial color="#ffb02e" side={2} />
          </mesh>
          <mesh position={[side * 0.055, -0.05, 0]} scale={[0.055, 0.06, 1]}>
            <circleGeometry args={[1, 20]} />
            <meshBasicMaterial color="#ff7f4d" side={2} />
          </mesh>
        </group>
      ))}
    </group>
  );
}

/** A speech bubble that follows the one who talks. The text and its size are set by `say`. */
function Bubble({
  height,
  hold,
}: {
  height: number;
  hold: (el: HTMLDivElement) => void;
}) {
  const anchor = useRef<Group>(null);
  const gl = useThree((s) => s.gl);
  const [el] = useState(() => {
    const div = document.createElement("div");
    div.className = styles.bubble;
    div.ariaHidden = "true";
    // more to the right than to the left, away from the buttons
    gsap.set(div, { scale: 0, xPercent: -18, yPercent: -100 });
    return div;
  });
  useEffect(() => {
    gl.domElement.parentElement?.appendChild(el);
    hold(el);
    return () => el.remove();
  });
  const at = useMemo(() => new Vector3(), []);
  useFrame(({ camera, size }) => {
    if (!anchor.current) return;
    anchor.current.getWorldPosition(at).project(camera);
    el.style.left = `${(at.x * 0.5 + 0.5) * size.width}px`;
    el.style.top = `${(-at.y * 0.5 + 0.5) * size.height}px`;
  });
  return <group ref={anchor} position={[0, height, 0]} />;
}

const calm = () =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

useGLTF.preload(["/models/agents.glb", "/models/agents_soon.glb"]);

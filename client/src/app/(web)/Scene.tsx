"use client";
import { useGLTF } from "@react-three/drei";
import { Canvas, useThree } from "@react-three/fiber";
import { Suspense } from "react";
import { Agent } from "@/modules/office/Agent";
import { AGENTS, SOON } from "@/modules/office/agents";
import styles from "./hero.module.css";

function Cast() {
  const { width, height } = useThree((s) => s.viewport);
  const { nodes } = useGLTF("/models/agents_soon.glb");
  const mobile = height / width > 0.6;
  const scale = width / (mobile ? 10 : 14);
  const side = mobile ? 0.408 : 0.404;
  const places = [
    [0.29, -0.45],
    [-side, 0.19],
    [-0.29, -0.45],
    [side, 0.1],
  ];
  return (
    <group scale={scale}>
      {AGENTS.map((look, i) => {
        const [x, y] = places[i];
        return (
          <group
            key={look.id}
            position={[(x * width) / scale, (y * height) / scale, 0]}
            rotation={[0.08, -x * 0.75, 0]}
          >
            <Agent
              look={{ ...look, place: [0, 0, 0] }}
              called={0}
              onGreet={() => true}
            />
          </group>
        );
      })}
      {SOON.map(({ id }, i) => {
        const [x, y] = [
          [-0.39, -0.16],
          [0.39, -0.25],
          [-0.09, -0.49],
        ][i];
        return (
          <group
            key={id}
            position={[(x * width) / scale, (y * height) / scale, 0]}
            rotation={[0.1, -x * 0.75, 0]}
          >
            <primitive object={nodes[id]} />
          </group>
        );
      })}
    </group>
  );
}
export default function Scene() {
  return (
    <div
      className={styles.canvas}
      role="img"
      aria-label="Seven 3D Aikya agents around the Home dashboard"
    >
      <Canvas
        orthographic
        camera={{ position: [0, 0, 12], zoom: 70 }}
        dpr={[1, 1.5]}
        frameloop="demand"
        gl={{ alpha: true, antialias: true }}
        fallback={null}
      >
        <hemisphereLight intensity={2} groundColor="#e9e4fa" />
        <directionalLight position={[-3, 5, 5]} intensity={2} />
        <Suspense fallback={null}>
          <Cast />
        </Suspense>
      </Canvas>
    </div>
  );
}

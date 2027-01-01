"use client";

// Auro himself, the same 3D model as in the office, standing in the welcome dialog. No background.
import { Canvas } from "@react-three/fiber";
import { Suspense } from "react";
import { NeutralToneMapping } from "three";
import { Agent } from "@/modules/office/Agent";
import { AGENTS, type AgentLook } from "@/modules/office/agents";

const Auro: AgentLook = { ...AGENTS[0], place: [0, 0, 0] };

export default function AuroModel({
  thumbsUp,
}: {
  /** plays his gesture once */
  thumbsUp: boolean;
}) {
  return (
    <Canvas
      orthographic
      frameloop="demand"
      dpr={[1, 2]}
      resize={{ scroll: false, debounce: 0, offsetSize: true }} // the dialog grows while it opens
      camera={{ position: [0, 2, 6], zoom: 84, near: 0.1, far: 20 }}
      onCreated={({ gl, camera }) => {
        gl.toneMapping = NeutralToneMapping;
        camera.lookAt(0, 0.72, 0);
      }}
    >
      {/* the light of the office, moved to where the camera is */}
      <hemisphereLight args={["#ffffff", "#e9ddcc", 1.25]} />
      <directionalLight position={[2, 7, 12]} intensity={1.5} />
      <ambientLight intensity={0.8} />
      <Suspense fallback={null}>
        <Agent look={Auro} onGreet={() => true} called={thumbsUp ? 1 : 0} />
      </Suspense>
    </Canvas>
  );
}

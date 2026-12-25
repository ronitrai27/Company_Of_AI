// The digital clock on the wall: a small dark box with a lit face, showing day, hours and minutes.
// It draws one frame when the minute changes, and none in between.
import { RoundedBox } from "@react-three/drei";
import { useEffect, useMemo, useState } from "react";
import { canvasTexture, drawClockFace, drawClockShadow } from "./textures";

const W = 0.96;
const H = 0.31;

function useMinute() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const tick = () => {
      clearTimeout(timer);
      const date = new Date();
      setNow(date);
      timer = setTimeout(tick, 60_000 - (date.getTime() % 60_000) + 20);
    };
    tick();
    // a hidden tab's timers run late: catch up as soon as it is seen again
    document.addEventListener("visibilitychange", tick);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, []);
  return now;
}

export function Clock({ position }: { position: [number, number, number] }) {
  const now = useMinute();
  const minute = Math.floor(now.getTime() / 60_000);
  // biome-ignore lint/correctness/useExhaustiveDependencies: only repaint when the minute changes
  const face = useMemo(
    () => canvasTexture(720, 240, drawClockFace(now)),
    [minute],
  );
  useEffect(() => () => face.dispose(), [face]);
  const shadow = useMemo(() => canvasTexture(360, 150, drawClockShadow), []);

  return (
    <group position={position}>
      {/* its shadow on the wall, a little lower */}
      <mesh position={[0.02, -0.03, 0.002]}>
        <planeGeometry args={[W * 1.2, H * 1.5]} />
        <meshBasicMaterial
          map={shadow}
          transparent
          depthWrite={false}
          toneMapped={false}
        />
      </mesh>
      {/* the metal case, lit by the room's lights so its sides show */}
      <RoundedBox
        args={[W, H, 0.07]}
        radius={0.03}
        smoothness={3}
        position={[0, 0, 0.04]}
      >
        <meshStandardMaterial
          color="#4a4f58"
          roughness={0.35}
          metalness={0.55}
        />
      </RoundedBox>
      <mesh position={[0, 0, 0.0765]}>
        <planeGeometry args={[W - 0.035, H - 0.035]} />
        <meshBasicMaterial map={face} transparent toneMapped={false} />
      </mesh>
    </group>
  );
}

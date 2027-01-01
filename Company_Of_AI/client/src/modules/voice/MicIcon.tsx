// A wide microphone that fills with colour as loud as you talk. The level goes straight into the drawing, not through
// React, so nothing else on the page is drawn again.
import { useEffect, useId, useRef } from "react";
import { micLevel } from "./call";

const [TOP, TALL] = [2, 13]; // of the head, in the drawing

export function MicIcon({
  off,
  live,
  className,
}: {
  off: boolean;
  /** on a call: follow your voice */
  live: boolean;
  className?: string;
}) {
  const fill = useRef<SVGRectElement>(null);
  const head = useId();

  useEffect(() => {
    if (!live || off) return;
    let shown = 0;
    let frame = requestAnimationFrame(function draw() {
      const level = micLevel();
      shown += (level - shown) * (level > shown ? 0.5 : 0.14); // up fast, down slowly
      fill.current?.setAttribute("y", String(TOP + TALL * (1 - shown)));
      fill.current?.setAttribute("opacity", String(0.45 + shown * 0.55));
      frame = requestAnimationFrame(draw);
    });
    return () => {
      cancelAnimationFrame(frame);
      fill.current?.setAttribute("y", String(TOP + TALL));
    };
  }, [live, off]);

  return (
    <svg
      viewBox="0 0 24 24"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <clipPath id={head}>
        <rect x="7" y={TOP} width="10" height={TALL} rx="5" />
      </clipPath>
      <rect
        ref={fill}
        clipPath={`url(#${head})`}
        x="7"
        y={TOP + TALL}
        width="10"
        height={TALL}
        stroke="none"
        className="fill-emerald-500"
      />
      <rect x="7" y={TOP} width="10" height={TALL} rx="5" />
      <path d="M3.8 10.8a8.2 8.2 0 0 0 16.4 0M12 19v3" />
      {off && <path d="M3 2.5 21 21.5" />}
    </svg>
  );
}

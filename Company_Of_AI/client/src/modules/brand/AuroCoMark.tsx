"use client";

import { type CSSProperties, useId, useState } from "react";
import {
  BASE,
  CORE_R,
  FADE_FROM,
  FADE_R,
  PEAK,
  PETAL_R,
  PETALS,
  WORD,
  WORD_WIDTH,
} from "./shapes";

const FULL = "M0 0h512v512H0z";

/**
 * The round Auro Co mark. It starts as one colour, turns once while the other colours bloom in, then
 * breathes slowly. Hovering plays it again. The motion lives in globals.css (.auro-co-*) and is off
 * for people who prefer reduced motion.
 */
export function AuroCoMark({ className }: { className?: string }) {
  const id = useId();
  const [run, setRun] = useState(0);

  return (
    <svg
      viewBox="0 0 512 512"
      className={className}
      aria-hidden="true"
      onPointerEnter={() => setRun((n) => n + 1)}
    >
      <defs>
        <clipPath id={`${id}clip`}>
          {PETALS.map((p) => (
            <circle key={p.color} cx={p.x} cy={p.y} r={PETAL_R} />
          ))}
          <circle cx={256} cy={256} r={CORE_R} />
        </clipPath>
        {PETALS.map((p) => (
          <radialGradient
            key={p.color}
            id={`${id}${p.color.slice(1)}`}
            gradientUnits="userSpaceOnUse"
            cx={p.x}
            cy={p.y}
            r={FADE_R}
          >
            <stop offset={FADE_FROM} stopColor={p.color} />
            <stop offset={1} stopColor={p.color} stopOpacity={0} />
          </radialGradient>
        ))}
      </defs>
      {/* a new key restarts the animation */}
      <g key={run} className="auro-co-breath">
        <g className="auro-co-turn">
          <g clipPath={`url(#${id}clip)`}>
            <path fill={BASE} d={FULL} />
            <path
              className="auro-co-single"
              fill={PETALS[0].color}
              d={FULL}
              opacity={0}
            />
            {PETALS.map((p, i) => (
              <path
                key={p.color}
                className="auro-co-petal"
                style={{ "--i": i } as CSSProperties}
                fill={`url(#${id}${p.color.slice(1)})`}
                d={FULL}
              />
            ))}
          </g>
        </g>
      </g>
      <path fill="#fff" d={PEAK} />
    </svg>
  );
}

/** Mark + AIKYΛ. The letters take the current text colour. */
export function AuroCoLogo({ className = "" }: { className?: string }) {
  return (
    <span
      role="img"
      aria-label="Auro Co"
      className={`inline-flex items-center gap-[0.45em] ${className}`}
    >
      <AuroCoMark className="h-[1.9em] w-[1.9em] overflow-visible" />
      <svg
        viewBox={`0 0 ${WORD_WIDTH} 100`}
        className="h-[0.92em] w-auto"
        aria-hidden="true"
      >
        <path fill="currentColor" d={WORD} />
      </svg>
    </span>
  );
}

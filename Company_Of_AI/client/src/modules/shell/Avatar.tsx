"use client";

import { useId, useState } from "react";

// [sky top left, sky bottom right, glow inside the cloud, foot of the cloud]
const SKIES = {
  day: ["#0a9bff", "#9cc4ff", "#35b0ff", "#b9dcff"],
  sun: ["#1b9ff5", "#eaff8a", "#c4e06a", "#f6f9a0"],
  dusk: ["#7a5cff", "#ffb38a", "#ff9ec4", "#ffd9c2"],
  mint: ["#00a99d", "#b8f5c9", "#4fd6b4", "#c9f7dc"],
  night: ["#0a8dff", "#04264f", "#1c7fc0", "#6f8aa8"],
} as const;
const NAMES = Object.keys(SKIES) as (keyof typeof SKIES)[];

// Where the pupils look, from the middle of the eye
const LOOKS = [
  [0, -4],
  [4, 2],
  [-4, 1],
  [3, -3],
];

const CLOUD =
  "M0 54C4 45 13 42 21 45 24 30 38 21 52 25 66 17 85 26 87 43 94 45 98 50 100 56V100H0Z";

/** The user's picture, or a little cloud of their own when there is none (or it fails to load). */
export default function Avatar({
  id,
  image,
  className = "size-9 rounded-[10px]",
}: {
  id: string;
  image?: string | null;
  /** how big and how round */
  className?: string;
}) {
  const [broken, setBroken] = useState(false);
  const shape = `shrink-0 ${className}`;

  if (image && !broken) {
    return (
      // biome-ignore lint/performance/noImgElement: a tiny picture from any host, nothing to optimise
      <img
        src={image}
        alt=""
        referrerPolicy="no-referrer"
        onError={() => setBroken(true)}
        className={`${shape} object-cover`}
      />
    );
  }
  return <Cloud n={numberFrom(id)} className={shape} />;
}

/** A cloud with big eyes. The number picks its sky, where it looks, and whether it squints. */
export function Cloud({ n, className }: { n: number; className?: string }) {
  const ref = useId(); // two clouds on one page must not share their gradients
  const name = NAMES[n % NAMES.length];
  const [from, to, glow, foot] = SKIES[name];
  const [x, y] = LOOKS[(n >>> 4) % LOOKS.length];
  const squints = (n >>> 8) % 3 === 0;

  return (
    <svg viewBox="0 0 100 100" className={className} aria-hidden="true">
      <defs>
        <linearGradient id={`${ref}sky`} x1="0" y1="0" x2="1" y2="0.8">
          <stop offset="0.1" stopColor={from} />
          <stop offset="1" stopColor={to} />
        </linearGradient>
        <linearGradient id={`${ref}sun`} x1="0" y1="0" x2="0" y2="1">
          <stop stopColor="#fbff4d" />
          <stop offset="1" stopColor="#ffb52e" />
        </linearGradient>
        <filter id={`${ref}soft`} x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="7" />
        </filter>
        <clipPath id={`${ref}cloud`}>
          <path d={CLOUD} />
        </clipPath>
        <clipPath id={`${ref}lid`}>
          <path d="M49 65.5 74 62Q79 62 79.5 67L81 75 49 79Z" />
        </clipPath>
      </defs>

      <path fill={`url(#${ref}sky)`} d="M0 0h100v100H0z" />
      {name === "sun" && (
        <circle cx="24" cy="32" r="19" fill={`url(#${ref}sun)`} />
      )}
      {name === "night" && (
        <path
          d="M27 8C10 16 8 38 22 50 34 52 40 46 40 46 25 40 21 24 27 8Z"
          fill="#ece9ff"
        />
      )}

      {/* white at the edge, the colour of the sky deeper inside */}
      <g clipPath={`url(#${ref}cloud)`}>
        <path d={CLOUD} fill="#fff" />
        <g filter={`url(#${ref}soft)`}>
          <path d="M-10 74h120v40H-10z" fill={foot} />
          <ellipse cx="52" cy="62" rx="34" ry="25" fill={glow} />
          {name === "sun" && (
            <ellipse cx="28" cy="54" rx="15" ry="9" fill="#ffbe3d" />
          )}
        </g>
      </g>

      <g fill="#fff">
        <circle cx="35" cy="71" r="13.5" />
        {!squints && <circle cx="65" cy="71" r="13.5" />}
      </g>
      <circle cx={35 + x} cy={71 + y} r="8" />
      {squints ? (
        <g clipPath={`url(#${ref}lid)`}>
          <path fill="#fff" d="M45 55h40v30H45z" />
          <circle cx={65 + x} cy="71" r="8" />
        </g>
      ) : (
        <circle cx={65 + x} cy={71 + y} r="8" />
      )}
    </svg>
  );
}

/** The same id always gives the same number (FNV-1a hash), so a cloud never changes. */
function numberFrom(id: string) {
  let hash = 2166136261;
  for (const char of id) {
    hash = Math.imul(hash ^ char.charCodeAt(0), 16777619);
  }
  return hash >>> 0;
}

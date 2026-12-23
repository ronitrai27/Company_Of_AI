"use client";

import { useState } from "react";

// [background, creature]
const COLORS = [
  ["#dbe7ff", "#5b8cff"],
  ["#ffe0d3", "#ff8a5c"],
  ["#d9f5e4", "#3dbb7b"],
  ["#ece2ff", "#9a75f5"],
  ["#ffdcea", "#f56fa3"],
  ["#fff0c9", "#f0b429"],
];

// What grows on top of the head: cat ears, bear ears, an antenna, a sprout, a tuft of hair
const TOPS = [
  <path key="cat" d="M10 18l1.5-9 7 5zM30 18l-1.5-9-7 5z" />,
  <path
    key="bear"
    d="M12 9.5a4 4 0 1 0 .01 0zM28 9.5a4 4 0 1 0 .01 0zM12 13h16v4H12z"
  />,
  <path key="antenna" d="M19.2 6.5h1.6V14h-1.6zM20 3.5a2.4 2.4 0 1 0 .01 0z" />,
  <path
    key="sprout"
    d="M19.3 14V9.5C16 10 14 8.5 13.5 5.5c3.5-.5 5.5 1 6.5 3 1-2 3-3.5 6.5-3-.5 3-2.5 4.5-5.8 4V14z"
  />,
  <path
    key="tuft"
    d="M14 14c0-4 2-6 4-7 0 2 .5 3 2 4 .5-2.5 2-4 4-4.5-.5 3 2 4 2 7.5z"
  />,
];

const MOUTHS = [
  "M17.5 27q2.5 2.5 5 0",
  "M18.5 27.5h3",
  "M18 26.8q1 1.5 2 0q1 1.5 2 0",
];

/** The user's picture, or a little creature of their own when there is none (or it fails to load). */
export default function Avatar({
  id,
  image,
}: {
  id: string;
  image?: string | null;
}) {
  const [broken, setBroken] = useState(false);
  const shape = "size-9 shrink-0 rounded-lg";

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

  const n = numberFrom(id);
  const [background, body] = COLORS[n % COLORS.length];
  return (
    <svg viewBox="0 0 40 40" className={shape} aria-hidden="true">
      <path fill={background} d="M0 0h40v40H0z" />
      <g fill={body}>
        {TOPS[(n >>> 4) % TOPS.length]}
        <path d="M20 12c7.5 0 12 5 12 12.5V40H8V24.5C8 17 12.5 12 20 12z" />
      </g>
      <g fill="#fff">
        <circle cx="15.3" cy="22" r="3.2" />
        <circle cx="24.7" cy="22" r="3.2" />
      </g>
      <g fill="#262130">
        <circle cx="15.9" cy="22.3" r="1.6" />
        <circle cx="24.1" cy="22.3" r="1.6" />
      </g>
      <path
        d={MOUTHS[(n >>> 8) % MOUTHS.length]}
        fill="none"
        stroke="#262130"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** The same id always gives the same number (FNV-1a hash), so a creature never changes. */
function numberFrom(id: string) {
  let hash = 2166136261;
  for (const char of id) {
    hash = Math.imul(hash ^ char.charCodeAt(0), 16777619);
  }
  return hash >>> 0;
}

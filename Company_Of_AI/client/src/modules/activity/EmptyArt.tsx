// Two small moving drawings for a panel with nothing in it. They take the agent's colour, all the rest is grey.
// The movement is in empty.module.css and stops for people who asked their computer for less motion.
import { useId } from "react";
import styles from "./empty.module.css";

type Props = { color: string };

/** This agent never got a message: an open mailbox. The flag waves and a moth flies out. */
export function Mailbox({ color }: Props) {
  const id = useId();
  const dark = `color-mix(in oklab, ${color} 45%, #171717)`;
  const mid = `color-mix(in oklab, ${color} 80%, #171717)`;
  return (
    <svg viewBox="0 0 240 200" className="h-44 w-auto" aria-hidden="true">
      <defs>
        <linearGradient id={`${id}post`} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0.35" stopColor="#fff" />
          <stop offset="1" stopColor="#000" />
        </linearGradient>
        <mask id={`${id}fade`}>
          <rect
            x="120"
            y="100"
            width="60"
            height="96"
            fill={`url(#${id}post)`}
          />
        </mask>
      </defs>
      <g mask={`url(#${id}fade)`}>
        <rect x="137" y="100" width="8" height="96" fill={mid} />
        <rect x="145" y="100" width="13" height="96" fill={dark} />
      </g>
      <path
        d="M98 26h52a37 37 0 0 1 37 37v35a3 3 0 0 1-2.4 2.900L123 117Z"
        fill={color}
      />
      <path d="M70 103V52.500a26.5 26.5 0 0 1 53 0V117Z" fill={dark} />
      <path d="M70 103l53-6v20Z" fill="#171717" opacity="0.35" />
      <path
        className={styles.door}
        d="M70 103l53 14-26 30c-8 9-20 15-33 15-15 0-24-9-24-21 0-5 2-9 5-12Z"
        fill={`color-mix(in oklab, ${color} 88%, #fff)`}
      />
      <circle cx="152" cy="76" r="10" fill={dark} />
      <path
        className={styles.flag}
        d="M152 76l17-17 8 7"
        fill="none"
        stroke="#fff"
        strokeWidth="6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <g className={styles.moth}>
        <path d="M0 0C-3-8-12-8-11-2-10 3-4 3 0 0Z" fill="#a3a3a3" />
        <path d="M0 0C3-8 12-8 11-2 10 3 4 3 0 0Z" fill="#d4d4d4" />
      </g>
    </svg>
  );
}

const COLUMNS = [0, 1, 2, 3, 4, 5];
const ROWS = [0, 1, 2, 3, 4]; // one more than you see, so the loop has no gap
const TILE = 42;

/** A new chat: a UFO looks for messages and finds only empty ones. */
export function Ufo({ color }: Props) {
  const id = useId();
  return (
    <svg viewBox="0 0 280 210" className="h-48 w-auto" aria-hidden="true">
      <defs>
        <linearGradient id={`${id}beam`} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="#fff" />
          <stop offset="1" stopColor="#000" />
        </linearGradient>
        <linearGradient id={`${id}body`} x1="0" x2="0" y1="0" y2="1">
          <stop
            offset="0"
            stopColor={`color-mix(in oklab, ${color} 75%, #fff)`}
          />
          <stop offset="1" stopColor={color} />
        </linearGradient>
        <mask id={`${id}light`}>
          <path d="M112 48h56l72 162H40Z" fill={`url(#${id}beam)`} />
        </mask>
      </defs>
      <g mask={`url(#${id}light)`}>
        <rect width="280" height="210" fill={color} opacity="0.45" />
        <g className={styles.tiles}>
          {ROWS.flatMap((row) =>
            COLUMNS.map((column) => (
              <g
                key={`${row}:${column}`}
                transform={`translate(${16 + column * TILE} ${30 + row * TILE})`}
              >
                <rect
                  width="36"
                  height="36"
                  rx="10"
                  fill="#fff"
                  opacity="0.45"
                />
                {/* the same bubbles in every row, or the loop would jump */}
                {column % 2 === 0 && (
                  <path
                    d="M12 11h12a3 3 0 0 1 3 3v6a3 3 0 0 1-3 3h-5l-4 4v-4h-3a3 3 0 0 1-3-3v-6a3 3 0 0 1 3-3Z"
                    fill="#fff"
                  />
                )}
              </g>
            )),
          )}
        </g>
        <rect
          className={styles.scan}
          y="40"
          width="280"
          height="16"
          fill="#fff"
          opacity="0.6"
        />
      </g>
      <g className={styles.ufo}>
        <path d="M116 34a24 24 0 0 1 48 0Z" fill="#262626" />
        <path
          d="M126 26a15 15 0 0 1 9-9"
          fill="none"
          stroke="#fff"
          strokeWidth="2.5"
          strokeLinecap="round"
          opacity="0.5"
        />
        <ellipse cx="140" cy="46" rx="48" ry="17" fill={`url(#${id}body)`} />
        <path
          d="M114 33c0 5 12 8 26 8s26-3 26-8"
          fill="none"
          stroke="#fff"
          strokeWidth="5"
          strokeLinecap="round"
        />
        <circle className={styles.lamp} cx="116" cy="49" r="4.5" />
        <circle className={styles.lamp} cx="140" cy="54" r="4.5" />
        <circle className={styles.lamp} cx="164" cy="49" r="4.5" />
      </g>
    </svg>
  );
}

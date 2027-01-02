// The sidebar's own icons: small white solids seen from a corner. One dark grey outline,
// and lighter lines for the edges inside it.
import type { ReactNode } from "react";

type IconProps = { className?: string };

function Solid({
  className,
  outline,
  children,
}: IconProps & { outline: string; children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={className}
      fill="none"
      strokeLinejoin="round"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <path d={outline} fill="#fff" />
      <g stroke="#94a3b8" strokeWidth="0.9">
        {children}
      </g>
      <path d={outline} stroke="#475569" strokeWidth="1.2" />
    </svg>
  );
}

export const HomeIcon = ({ className }: IconProps) => (
  <Solid
    className={className}
    outline="M12 22.2 3.5 17.7v-6.5L12 1.8l8.5 9.4v6.5z"
  >
    <path d="M3.5 11.2 12 15.7l8.5-4.5M12 1.8v20.4" />
    <path d="M14.8 20.7v-4l2.9-1.5v4" />
  </Solid>
);

/** A plug: a box with two pins. */
export const ConnectionsIcon = ({ className }: IconProps) => (
  <svg
    viewBox="0 0 24 24"
    className={className}
    fill="#fff"
    stroke="#475569"
    strokeWidth="1.2"
    strokeLinejoin="round"
    strokeLinecap="round"
    aria-hidden="true"
  >
    <path d="M3.5 11.7 12 7.2l8.5 4.5v6L12 22.2l-8.5-4.5z" />
    <path
      d="M3.5 11.7 12 16.2l8.5-4.5M12 16.2v6"
      fill="none"
      stroke="#94a3b8"
      strokeWidth="0.9"
    />
    <path d="M7.1 11.6V4.4a1.4.8 0 0 1 2.8 0v7.2a1.4.8 0 0 1-2.8 0zM14.1 11.6V4.4a1.4.8 0 0 1 2.8 0v7.2a1.4.8 0 0 1-2.8 0z" />
  </svg>
);

/** Three layers on top of each other: one step after another. */
export const ActivityIcon = ({ className }: IconProps) => (
  <svg
    viewBox="0 0 24 24"
    className={className}
    fill="#fff"
    stroke="#475569"
    strokeWidth="1.2"
    strokeLinejoin="round"
    strokeLinecap="round"
    aria-hidden="true"
  >
    <path d="M3.5 15.6 12 11.1l8.5 4.5v2L12 22.1l-8.5-4.5z" />
    <path d="M3.5 10.9 12 6.4l8.5 4.5v2L12 17.4l-8.5-4.5z" />
    <path d="M3.5 6.2 12 1.7l8.5 4.5v2L12 12.7 3.5 8.2z" />
    <path
      d="M3.5 6.2 12 10.7l8.5-4.5M12 10.7v2M3.5 12.9l8.5 4.5 8.5-4.5"
      fill="none"
      stroke="#94a3b8"
      strokeWidth="0.9"
    />
  </svg>
);

/** A paint roller: change how the office looks. */
export const StyleIcon = ({ className }: IconProps) => (
  <svg
    viewBox="0 0 24 24"
    className={className}
    fill="#fff"
    stroke="#475569"
    strokeWidth="1.2"
    strokeLinejoin="round"
    strokeLinecap="round"
    aria-hidden="true"
  >
    <path d="M17.5 5.6h3v5.9H12v3" fill="none" />
    <rect x="3.2" y="2.4" width="14.3" height="6.4" rx="1.6" />
    <rect x="10.1" y="14.3" width="3.8" height="7.5" rx="1.4" />
    <path
      d="M5.8 4.6h9.1M5.8 6.6h5.4M12 16.6v3"
      fill="none"
      stroke="#94a3b8"
      strokeWidth="0.9"
    />
  </svg>
);

/** A standing page with lines on it: what was written down. */
export const AuditIcon = ({ className }: IconProps) => (
  <Solid
    className={className}
    outline="M4 5.4 14.5 1.8 20 4.6v14L9.5 22.2 4 19.4z"
  >
    <path d="M4 5.4l5.5 2.8L20 4.6M9.5 8.2v14" />
    <path d="M12 10.6l5.5-1.9M12 13.8l5.5-1.9M12 17l3.6-1.2" stroke="#475569" />
  </Solid>
);

export const SettingsIcon = ({ className }: IconProps) => (
  <Solid className={className} outline="M2 8.5 7 3.5h10l5 5v7l-5 5H7l-5-5z">
    <path d="M2 8.5l5 5h10l5-5M7 13.5v7M17 13.5v7" />
    <ellipse
      cx="12"
      cy="8.5"
      rx="4"
      ry="2.1"
      stroke="#475569"
      strokeWidth="1.1"
    />
  </Solid>
);

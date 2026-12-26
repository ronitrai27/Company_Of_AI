// The sidebar's own icons: small white solids seen from a corner. One soft grey outline, never dark,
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
      <g stroke="#cbd5e1" strokeWidth="0.9">
        {children}
      </g>
      <path d={outline} stroke="#8492a6" strokeWidth="1.2" />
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

export const SettingsIcon = ({ className }: IconProps) => (
  <Solid className={className} outline="M2 8.5 7 3.5h10l5 5v7l-5 5H7l-5-5z">
    <path d="M2 8.5l5 5h10l5-5M7 13.5v7M17 13.5v7" />
    <ellipse
      cx="12"
      cy="8.5"
      rx="4"
      ry="2.1"
      stroke="#8492a6"
      strokeWidth="1.1"
    />
  </Solid>
);

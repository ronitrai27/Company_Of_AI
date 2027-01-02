import type { ReactNode } from "react";

/** A picture with a name that can be picked, in a <ul>. */
export const Choice = ({
  on,
  name,
  wide,
  onClick,
  children,
}: {
  on: boolean;
  name: string;
  /** a 3:2 picture that fills its frame; otherwise a square with some space around */
  wide?: boolean;
  onClick: () => void;
  children: ReactNode;
}) => (
  <li>
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={`group w-full cursor-pointer rounded-xl border p-1 text-center outline-none transition-colors focus-visible:ring-2 focus-visible:ring-neutral-900 ${
        on
          ? "border-neutral-900"
          : "border-neutral-300 hover:border-neutral-400"
      }`}
    >
      <span
        className={`relative block overflow-hidden rounded-lg bg-neutral-100 ${wide ? "aspect-[3/2]" : "aspect-square p-1.5"}`}
      >
        {children}
      </span>
      <span className="block truncate py-1 text-xs font-medium text-neutral-900">
        {name}
      </span>
    </button>
  </li>
);

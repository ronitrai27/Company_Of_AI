// Our own little colour drawings for the agent sheet. Plain SVG, 40 x 40.

const art = "size-9 shrink-0";

/** Role: a name badge on a lanyard. */
export const RoleArt = () => (
  <svg viewBox="0 0 40 40" className={art} aria-hidden="true">
    <rect width="40" height="40" rx="12" fill="#ede9fe" />
    <path d="M14 5 20 15 26 5" fill="none" stroke="#8b5cf6" strokeWidth="3" />
    <rect x="9" y="13" width="22" height="21" rx="4" fill="#fff" />
    <path d="M9 17a4 4 0 0 1 4-4h14a4 4 0 0 1 4 4v2H9z" fill="#6366f1" />
    <rect x="17" y="12" width="6" height="4" rx="1.5" fill="#c4b5fd" />
    <circle cx="16" cy="25" r="3.2" fill="#fb923c" />
    <path d="M11.5 32a4.5 4 0 0 1 9 0z" fill="#f97316" />
    <rect x="23" y="23" width="5" height="2.2" rx="1.1" fill="#a5b4fc" />
    <rect x="23" y="27.5" width="4" height="2.2" rx="1.1" fill="#c7d2fe" />
  </svg>
);

/** Work: a target with an arrow in the middle. */
export const WorkArt = () => (
  <svg viewBox="0 0 40 40" className={art} aria-hidden="true">
    <rect width="40" height="40" rx="12" fill="#ffedd5" />
    <circle cx="18" cy="22" r="13" fill="#fb7185" />
    <circle cx="18" cy="22" r="9" fill="#fff" />
    <circle cx="18" cy="22" r="5.5" fill="#fb7185" />
    <circle cx="18" cy="22" r="2" fill="#fff" />
    <path
      d="M18 22 31 9"
      stroke="#334155"
      strokeWidth="2.4"
      strokeLinecap="round"
    />
    <path d="m28 12 1-6 3 3 3 3-6 1z" fill="#14b8a6" />
    <circle cx="8" cy="8" r="2" fill="#fbbf24" />
  </svg>
);

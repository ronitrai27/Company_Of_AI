// Asks before an agent is laid off. The red button has to be held down, so it never happens by accident.
import { Loader2, UserMinus } from "lucide-react";
import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import type { Teammate } from "@/modules/office/agents";

const HOLD_MS = 1500;

export function LayoffDialog({
  agent,
  onLayOff,
  onClose,
}: {
  agent: Teammate;
  /** resolves to false if it did not work */
  onLayOff: () => Promise<boolean>;
  onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => dialog.current?.showModal(), []);

  const layOff = async () => {
    setBusy(true);
    if (!(await onLayOff())) setBusy(false);
  };

  return (
    <dialog
      ref={dialog}
      aria-labelledby="layoff-title"
      aria-describedby="layoff-text"
      onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && onClose()}
      onKeyDown={(e) => e.key === "Escape" && e.stopPropagation()} // Escape also closes the agent's panel
      className="m-auto w-100 max-w-[calc(100%-2rem)] rounded-3xl bg-white p-0 text-neutral-900 shadow-[0_24px_70px_rgba(0,0,0,0.22)] transition duration-200 backdrop:bg-neutral-900/30 backdrop:backdrop-blur-[2px] motion-reduce:transition-none starting:translate-y-2 starting:scale-[0.97] starting:opacity-0"
    >
      <div className="flex flex-col items-center p-6 text-center">
        <span
          className="size-18 overflow-hidden rounded-2xl"
          style={{ backgroundColor: `${agent.color}38` }}
        >
          <Image
            src={`/agents/${agent.id}.webp`}
            alt=""
            width={160}
            height={160}
            unoptimized
            className="size-full object-contain"
          />
        </span>
        <h2
          id="layoff-title"
          className="mt-4 text-lg font-semibold tracking-tight"
        >
          Lay off {agent.name}?
        </h2>
        <p
          id="layoff-text"
          className="mt-1.5 text-sm leading-relaxed text-pretty text-neutral-600"
        >
          {agent.name} leaves the office, and all their running and open tasks
          are cancelled. Cancelled tasks don't come back, also if you hire{" "}
          {agent.name} again.
        </p>
        <div className="mt-6 flex w-full gap-2">
          <button
            type="button"
            onClick={onClose}
            className="h-11 flex-1 cursor-pointer rounded-full border border-neutral-300 text-sm font-medium outline-none transition-colors hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900"
          >
            Cancel
          </button>
          <HoldButton busy={busy} onHeld={layOff} />
        </div>
      </div>
    </dialog>
  );
}

/** Fills with red while it is held, with the mouse, a finger, Space or Enter. Letting go early empties it. */
function HoldButton({ busy, onHeld }: { busy: boolean; onHeld: () => void }) {
  const [holding, setHolding] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  const stop = () => {
    clearTimeout(timer.current);
    setHolding(false);
  };
  const start = () => {
    if (busy) return;
    clearTimeout(timer.current);
    setHolding(true);
    timer.current = setTimeout(() => {
      setHolding(false);
      onHeld();
    }, HOLD_MS);
  };
  const isPress = (key: string) => key === " " || key === "Enter";
  const Icon = busy ? Loader2 : UserMinus;

  return (
    <button
      type="button"
      aria-disabled={busy}
      onPointerDown={(e) => e.button === 0 && start()}
      onPointerUp={stop}
      onPointerLeave={stop}
      onPointerCancel={stop}
      onContextMenu={(e) => e.preventDefault()} // a long press on a phone opens a menu
      onKeyDown={(e) => {
        if (!isPress(e.key)) return;
        e.preventDefault();
        if (!e.repeat) start();
      }}
      onKeyUp={(e) => isPress(e.key) && stop()}
      onBlur={stop}
      className="relative h-11 flex-[1.4] cursor-pointer touch-none overflow-hidden rounded-full bg-neutral-100 text-sm font-medium outline-none select-none focus-visible:ring-2 focus-visible:ring-red-600 aria-disabled:cursor-default"
    >
      <span
        aria-hidden="true"
        className="absolute inset-0 origin-left bg-red-200 transition-transform ease-linear"
        style={{
          transform: `scaleX(${holding || busy ? 1 : 0})`,
          transitionDuration: `${holding ? HOLD_MS : 200}ms`,
        }}
      />
      <span className="relative flex items-center justify-center gap-2">
        <Icon
          className={`size-4 text-red-600 ${busy ? "animate-spin" : ""}`}
          aria-hidden="true"
        />
        {busy ? "Laying off…" : "Hold to lay off"}
      </span>
    </button>
  );
}

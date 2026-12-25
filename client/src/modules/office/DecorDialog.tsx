import { ArrowRight, X } from "lucide-react";
import Image from "next/image";
import { type ReactNode, useEffect, useRef } from "react";
import {
  ITEMS,
  itemIn,
  pictureOf,
  SLOTS,
  type SlotId,
  slotAfter,
  slotOf,
} from "./decor";
import { useLook } from "./look";

/** Small, over the top right of the office: what can stand in the picked place. Next goes to the following place that can be changed. */
export function DecorDialog({
  picked,
  onPick,
  onClose,
}: {
  picked: SlotId;
  onPick: (slot: SlotId) => void;
  onClose: () => void;
}) {
  const { placed, place } = useLook();
  const slot = slotOf(picked);
  const next = slotAfter(picked);
  const now = itemIn(slot, placed);

  const dialog = useRef<HTMLDivElement>(null);
  useEffect(() => dialog.current?.focus({ preventScroll: true }), []);

  return (
    <div
      ref={dialog}
      role="dialog"
      aria-labelledby="decor-title"
      tabIndex={-1}
      className="absolute top-4 right-4 z-20 flex max-h-[calc(100%-2rem)] w-84 flex-col rounded-2xl border border-neutral-300 bg-white outline-none transition duration-300 motion-reduce:transition-none starting:translate-x-4 starting:opacity-0"
    >
      <header className="flex items-start justify-between pt-4 pr-3 pb-3 pl-5">
        <div>
          <h2
            id="decor-title"
            aria-live="polite"
            className="text-base font-semibold text-neutral-900"
          >
            {slot.name}
          </h2>
          <p className="text-sm text-neutral-500">
            {SLOTS.indexOf(slot) + 1} of {SLOTS.length} things you can change
          </p>
        </div>
        <button
          type="button"
          aria-label="Close"
          title="Close"
          onClick={onClose}
          className="grid size-8 cursor-pointer place-items-center rounded-xl text-neutral-600 outline-none transition-colors hover:bg-neutral-100 hover:text-neutral-900 focus-visible:ring-2 focus-visible:ring-neutral-900"
        >
          <X className="size-4" aria-hidden="true" />
        </button>
      </header>

      <ul
        key={picked} // a new place starts at the top of its list
        className="grid min-h-0 auto-rows-min grid-cols-3 gap-2 overflow-y-auto px-4 pt-0.5 pb-4"
      >
        {ITEMS[slot.kind].map(({ id, name }) => (
          <Choice
            key={id}
            on={now === id}
            name={name}
            onClick={() => place(slot.id, id)}
          >
            <Image
              src={pictureOf(slot.kind, id)}
              alt=""
              width={320}
              height={320}
              unoptimized
              className="size-full object-contain transition-transform duration-200 group-hover:scale-105 motion-reduce:transition-none"
            />
          </Choice>
        ))}
        {slot.removable && (
          <Choice
            on={now === null}
            name="Nothing"
            onClick={() => place(slot.id, null)}
          >
            <span className="grid size-full place-items-center">
              <span className="h-3/5 w-4/5 rounded-lg border-2 border-dashed border-neutral-300" />
            </span>
          </Choice>
        )}
      </ul>

      <footer className="border-t border-neutral-200 px-4 py-3">
        <button
          type="button"
          onClick={() => onPick(next.id)}
          className="flex h-10 w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-neutral-900 text-sm font-medium text-white outline-none transition-colors hover:bg-neutral-700 focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2"
        >
          Next: {next.name}
          <ArrowRight className="size-4" aria-hidden="true" />
        </button>
      </footer>
    </div>
  );
}

const Choice = ({
  on,
  name,
  onClick,
  children,
}: {
  on: boolean;
  name: string;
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
          : "border-neutral-200 hover:border-neutral-400"
      }`}
    >
      <span className="block aspect-square rounded-lg bg-neutral-100 p-1.5">
        {children}
      </span>
      <span className="block truncate py-1 text-xs font-medium text-neutral-900">
        {name}
      </span>
    </button>
  </li>
);

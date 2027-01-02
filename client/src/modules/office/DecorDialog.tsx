import { ArrowRight, X } from "lucide-react";
import Image from "next/image";
import { useEffect, useRef } from "react";
import { Dropdown } from "@/modules/agent/Dropdown";
import { Picture } from "@/modules/shell/Picture";
import { Choice } from "./Choice";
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
import { OfficeStyle } from "./OfficeStyle";

/** Small, over the top right of the office. Style changes all of it at once, Items one place after the other. */
export function DecorDialog({
  picked,
  onPick,
  onStyle,
  onClose,
}: {
  picked: SlotId | "style";
  onPick: (slot: SlotId) => void;
  onStyle: () => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDivElement>(null);
  useEffect(() => dialog.current?.focus({ preventScroll: true }), []);

  return (
    <div
      ref={dialog}
      role="dialog"
      aria-labelledby="decor-title"
      tabIndex={-1}
      className="absolute top-2 right-4 z-20 flex max-h-[calc(100%-1.5rem)] w-84 flex-col rounded-2xl border border-neutral-300 bg-white outline-none transition duration-300 motion-reduce:transition-none starting:translate-x-4 starting:opacity-0"
    >
      <header className="flex items-center justify-between pt-3 pr-3 pb-2 pl-4">
        <h2
          id="decor-title"
          className="text-base font-semibold text-neutral-900"
        >
          What do you want to change?
        </h2>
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

      <div className="mx-4 mb-3 grid grid-cols-2 gap-1 rounded-xl bg-neutral-100 p-1">
        <Tab on={picked === "style"} onClick={onStyle}>
          Style
        </Tab>
        <Tab
          on={picked !== "style"}
          onClick={() => picked === "style" && onPick(SLOTS[0].id)}
        >
          Items
        </Tab>
      </div>

      {picked === "style" ? (
        <OfficeStyle />
      ) : (
        <Items picked={picked} onPick={onPick} />
      )}
    </div>
  );
}

const Tab = ({
  on,
  onClick,
  children,
}: {
  on: boolean;
  onClick: () => void;
  children: string;
}) => (
  <button
    type="button"
    aria-pressed={on}
    onClick={onClick}
    className={`h-8 cursor-pointer rounded-lg text-sm font-medium outline-none transition-colors focus-visible:ring-2 focus-visible:ring-neutral-900 ${
      on
        ? "bg-white text-neutral-900 shadow-sm"
        : "text-neutral-600 hover:text-neutral-900"
    }`}
  >
    {children}
  </button>
);

/** What can stand in the picked place. The list at the top goes to any place that can be changed, Next to the following one. */
function Items({
  picked,
  onPick,
}: {
  picked: SlotId;
  onPick: (slot: SlotId) => void;
}) {
  const { placed, place } = useLook();
  const slot = slotOf(picked);
  const next = slotAfter(picked);
  const now = itemIn(slot, placed);

  // every place, with a picture and the name of what stands there now
  const places = SLOTS.map((s) => {
    const item = itemIn(s, placed);
    return {
      id: s.id,
      name: s.name,
      note: ITEMS[s.kind].find((i) => i.id === item)?.name ?? "Nothing",
      icon: item ? (
        <Image
          src={pictureOf(s.kind, item)}
          alt=""
          width={320}
          height={320}
          unoptimized
          className="size-6 shrink-0 object-contain"
        />
      ) : (
        <span className="size-6 shrink-0 rounded-md border border-dashed border-neutral-300" />
      ),
    };
  });

  return (
    <>
      <div className="px-4 pb-3">
        <Dropdown
          id="decor-place"
          aria={{ "aria-label": "Place in the office" }}
          value={picked}
          onChange={(id) => onPick(id as SlotId)}
          options={places}
        />
      </div>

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
            <Picture
              src={pictureOf(slot.kind, id)}
              width={320}
              height={320}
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

      <footer className="border-t border-neutral-300 px-4 py-3">
        <button
          type="button"
          onClick={() => onPick(next.id)}
          className="flex h-10 w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-neutral-900 text-sm font-medium text-white outline-none transition-colors hover:bg-neutral-700 focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2"
        >
          Next: {next.name}
          <ArrowRight className="size-4" aria-hidden="true" />
        </button>
      </footer>
    </>
  );
}

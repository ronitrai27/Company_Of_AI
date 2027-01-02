import { ArrowRight, Download, Upload, X } from "lucide-react";
import Image from "next/image";
import { type ChangeEvent, type ReactNode, useEffect, useRef } from "react";
import { toast } from "sonner";
import { Dropdown } from "@/modules/agent/Dropdown";
import { Picture } from "@/modules/shell/Picture";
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
import { parseOfficeDesign, serializeOfficeDesign } from "./officeDesign";

/** Small, over the top right of the office: what can stand in the picked place. The list at the top goes to any place that can be changed, Next to the following one. */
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

  const fileInput = useRef<HTMLInputElement>(null);

  function exportDesign() {
    try {
      const { placed, background } = useLook.getState();
      const text = serializeOfficeDesign(placed, background);
      const url = URL.createObjectURL(
        new Blob([text], { type: "application/json" }),
      );
      const link = document.createElement("a");
      link.href = url;
      link.download = "office-design.json";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      toast.error("Couldn't export your office design.");
    }
  }

  async function importDesign(event: ChangeEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = "";
    if (!file) return;

    if (file.size > 64 * 1024) {
      toast.error("This design file is too large.");
      return;
    }

    try {
      const { design, skipped } = parseOfficeDesign(await file.text());

      const message = skipped
        ? `Replace your current office design? ${skipped} unsupported decorations will be skipped.`
        : "Replace your current office design?";

      if (!window.confirm(message)) return;

      if (!useLook.getState().replaceDesign(design)) {
        toast.error("Your office is not ready yet. Try again.");
        return;
      }

      toast.success("Office design applied.");
    } catch {
      toast.error("Invalid office design file. Your office has not changed.");
    }
  }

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
        <input
          ref={fileInput}
          type="file"
          accept=".json,application/json"
          onChange={importDesign}
          hidden
        />
        <div className="mb-2 grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={exportDesign}
            className="flex h-10 items-center justify-center gap-2 rounded-xl border border-neutral-300 text-sm font-medium text-neutral-900 hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900"
          >
            <Download className="size-4" aria-hidden="true" />
            Export design
          </button>
          <button
            type="button"
            onClick={() => fileInput.current?.click()}
            className="flex h-10 items-center justify-center gap-2 rounded-xl border border-neutral-300 text-sm font-medium text-neutral-900 hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900"
          >
            <Upload className="size-4" aria-hidden="true" />
            Import design
          </button>
        </div>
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
          : "border-neutral-300 hover:border-neutral-400"
      }`}
    >
      <span className="relative block aspect-square rounded-lg bg-neutral-100 p-1.5">
        {children}
      </span>
      <span className="block truncate py-1 text-xs font-medium text-neutral-900">
        {name}
      </span>
    </button>
  </li>
);

// A select we can style: a button that opens a list. Mouse and keyboard (arrows, Home, End, Enter,
// Escape, Tab) work as in the native one.
import { Check, ChevronDown } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";

export function Dropdown({
  id,
  value,
  onChange,
  options,
  aria,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  options: { id: string; name: string; note?: string; icon?: ReactNode }[];
  /** its name, when there is no <label> for it */
  aria?: React.AriaAttributes;
}) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0); // what Enter would pick
  const list = useRef<HTMLDivElement>(null);
  const chosen = options.find((o) => o.id === value);

  const show = () => {
    setActive(
      Math.max(
        0,
        options.findIndex((o) => o.id === value),
      ),
    );
    setOpen(true);
  };
  const pick = (i: number) => {
    onChange(options[i].id);
    setOpen(false);
  };

  // keeps the list itself, and the marked row, in sight
  useEffect(() => {
    if (!open) return;
    list.current?.scrollIntoView({ block: "nearest" });
    list.current?.children[active]?.scrollIntoView({ block: "nearest" });
  }, [open, active]);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (!open) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        show();
      }
      return;
    }
    const last = options.length - 1;
    const to: Record<string, number> = {
      ArrowDown: Math.min(active + 1, last),
      ArrowUp: Math.max(active - 1, 0),
      Home: 0,
      End: last,
    };
    if (e.key in to) setActive(to[e.key]);
    else if (e.key === "Enter" || e.key === " ") pick(active);
    else if (e.key === "Escape")
      setOpen(false); // only the list, not the sheet
    else {
      if (e.key === "Tab") setOpen(false);
      return;
    }
    e.preventDefault();
    e.stopPropagation();
  };

  return (
    <div className="relative min-w-0 flex-1">
      <button
        id={id}
        type="button"
        role="combobox"
        {...aria}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-activedescendant={open ? `${id}-${options[active].id}` : undefined}
        onClick={() => (open ? setOpen(false) : show())}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
        className={`flex h-9 w-full cursor-pointer items-center gap-2 rounded-xl border bg-white px-3 text-left text-[13px] outline-none transition-colors focus-visible:border-neutral-900 ${
          open
            ? "border-neutral-900"
            : "border-neutral-300 hover:border-neutral-400"
        }`}
      >
        {chosen?.icon}
        <span className="font-medium text-neutral-900">{chosen?.name}</span>
        <span className="min-w-0 flex-1 truncate text-neutral-600">
          {chosen?.note}
        </span>
        <ChevronDown
          className={`size-4 shrink-0 text-neutral-600 transition-transform duration-200 motion-reduce:transition-none ${open ? "rotate-180" : ""}`}
          aria-hidden="true"
        />
      </button>

      {open && (
        <div
          ref={list}
          id={`${id}-list`}
          role="listbox"
          tabIndex={-1}
          className="absolute inset-x-0 top-full z-10 mt-1.5 max-h-56 origin-top overflow-y-auto rounded-xl border border-neutral-300 bg-white p-1 shadow-[0_12px_32px_rgba(0,0,0,0.12)] transition duration-150 ease-out motion-reduce:transition-none starting:-translate-y-1 starting:scale-[0.98] starting:opacity-0"
        >
          {options.map((o, i) => (
            // biome-ignore lint/a11y/useKeyWithClickEvents: the keys are handled by the button, which keeps focus
            <div
              key={o.id}
              id={`${id}-${o.id}`}
              role="option"
              tabIndex={-1}
              aria-selected={o.id === value}
              onMouseDown={(e) => e.preventDefault()} // the button keeps the focus
              onMouseEnter={() => setActive(i)}
              onClick={() => pick(i)}
              className={`flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-[13px] ${
                i === active ? "bg-neutral-100" : ""
              }`}
            >
              {o.icon}
              <span className="font-medium text-neutral-900">{o.name}</span>
              <span className="min-w-0 flex-1 truncate text-neutral-600">
                {o.note}
              </span>
              {o.id === value && (
                <Check
                  className="size-4 shrink-0 text-neutral-900"
                  aria-hidden="true"
                />
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

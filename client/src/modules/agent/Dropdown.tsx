// A select we can style: a button that opens a list. Mouse and keyboard (arrows, Home, End, Enter,
// Escape, Tab) work as in the native one.
import { Check, ChevronDown, Trash2 } from "lucide-react";
import { Fragment, type ReactNode, useEffect, useRef, useState } from "react";

export function Dropdown({
  id,
  value,
  onChange,
  onDelete,
  options,
  aria,
  title,
  wide = false,
  corners = "rounded-xl",
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  /** gives every row a bin. Called after a second click on "Delete" (or the Delete key twice) */
  onDelete?: (id: string) => void;
  /** options of the same group stand together under its name, with a line between groups */
  options: {
    id: string;
    name: string;
    note?: string;
    icon?: ReactNode;
    group?: string;
  }[];
  /** what is being chosen, said at the top of the list */
  title?: string;
  /** the list is twice as wide as the button, to the right of it */
  wide?: boolean;
  /** its name, when there is no <label> for it */
  aria?: React.AriaAttributes;
  /** how round the button and its list are, to match what is around it */
  corners?: "rounded-xl" | "rounded-lg" | "rounded-md";
}) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0); // what Enter would pick
  const [sure, setSure] = useState(""); // the row that asks "Delete for good?"
  const list = useRef<HTMLDivElement>(null);
  const chosen = options.find((o) => o.id === value);

  const show = () => {
    setActive(
      Math.max(
        0,
        options.findIndex((o) => o.id === value),
      ),
    );
    setSure("");
    setOpen(true);
  };
  const remove = (id: string) => {
    if (sure !== id) return setSure(id);
    onDelete?.(id);
    setOpen(false);
  };
  const pick = (i: number) => {
    onChange(options[i].id);
    setOpen(false);
  };

  // keeps the list itself, and the marked row, in sight
  useEffect(() => {
    if (!open) return;
    list.current?.scrollIntoView({ block: "nearest" });
    list.current
      ?.querySelectorAll('[role="option"]')
      [active]?.scrollIntoView({ block: "nearest" });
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
    if (e.key in to) {
      setActive(to[e.key]);
      setSure("");
    } else if (e.key === "Delete" && onDelete) remove(options[active].id);
    else if (e.key === "Escape" && sure) setSure("");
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
        className={`flex h-9 w-full cursor-pointer items-center gap-2 ${corners} border bg-white px-3 text-left text-[13px] outline-none transition-colors focus-visible:border-neutral-900 ${
          open
            ? "border-neutral-900"
            : "border-neutral-300 hover:border-neutral-400"
        }`}
      >
        {chosen?.icon}
        <span className="truncate font-medium text-neutral-900">
          {chosen?.name}
        </span>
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
          className={`absolute top-full z-10 mt-1.5 ${wide ? "left-0 w-[calc(200%+1rem)]" : "inset-x-0"} ${title ? "max-h-80" : "max-h-56"} origin-top overflow-y-auto ${corners} border border-neutral-300 bg-white p-1 shadow-[0_12px_32px_rgba(0,0,0,0.12)] transition duration-150 ease-out motion-reduce:transition-none starting:-translate-y-1 starting:scale-[0.98] starting:opacity-0`}
        >
          {title && (
            <div
              role="presentation"
              className="mb-1 border-b border-neutral-300 px-2.5 pt-1 pb-1.5 text-[13px] font-semibold text-neutral-900"
            >
              {title}
            </div>
          )}
          {options.map((o, i) => (
            <Fragment key={o.id}>
              {o.group && o.group !== options[i - 1]?.group && (
                <div
                  role="presentation"
                  className={`px-2.5 pb-1 text-xs font-medium text-neutral-600 ${i > 0 ? "mt-1 border-t border-neutral-300 pt-2" : "pt-1"}`}
                >
                  {o.group}
                </div>
              )}
              {/* biome-ignore lint/a11y/useKeyWithClickEvents: the keys are handled by the button, which keeps focus */}
              <div
                id={`${id}-${o.id}`}
                role="option"
                tabIndex={-1}
                aria-selected={o.id === value}
                onMouseDown={(e) => e.preventDefault()} // the button keeps the focus
                onMouseEnter={() => setActive(i)}
                onClick={() => pick(i)}
                className={`flex min-h-8.5 cursor-pointer items-center gap-2 ${corners} px-2.5 py-1 text-[13px] ${
                  i === active ? "bg-neutral-100" : ""
                }`}
              >
                {o.icon}
                <span
                  className={`truncate font-medium text-neutral-900 ${onDelete ? "min-w-0 flex-1" : ""}`}
                >
                  {o.name}
                </span>
                {sure === o.id ? (
                  <SureRow
                    onYes={() => remove(o.id)}
                    onNo={() => setSure("")}
                  />
                ) : (
                  <>
                    <span
                      className={`truncate text-neutral-600 ${onDelete ? "shrink-0" : "min-w-0 flex-1"}`}
                    >
                      {o.note}
                    </span>
                    {o.id === value && (
                      <Check
                        className="size-4 shrink-0 text-neutral-900"
                        aria-hidden="true"
                      />
                    )}
                    {onDelete && (
                      <button
                        type="button"
                        tabIndex={-1}
                        aria-label={`Delete ${o.name}`}
                        title="Delete for good"
                        onClick={(e) => {
                          e.stopPropagation(); // not: open this chat
                          remove(o.id);
                        }}
                        className="grid size-6.5 shrink-0 cursor-pointer place-items-center rounded-md text-neutral-600 transition-colors hover:bg-red-50 hover:text-red-600"
                      >
                        <Trash2 className="size-3.5" aria-hidden="true" />
                      </button>
                    )}
                  </>
                )}
              </div>
            </Fragment>
          ))}
        </div>
      )}
    </div>
  );
}

/** Instead of the date and the bin, once the bin was clicked. */
function SureRow({ onYes, onNo }: { onYes: () => void; onNo: () => void }) {
  const button =
    "h-6.5 cursor-pointer rounded-md px-2 text-xs font-medium transition-colors";
  const only = (use: () => void) => (e: React.MouseEvent) => {
    e.stopPropagation(); // not: open this chat
    use();
  };
  return (
    <span className="flex shrink-0 items-center gap-1">
      <span className="mr-1 text-xs text-neutral-600">Delete for good?</span>
      <button
        type="button"
        tabIndex={-1}
        onClick={only(onYes)}
        className={`${button} bg-red-600 text-white hover:bg-red-700`}
      >
        Delete
      </button>
      <button
        type="button"
        tabIndex={-1}
        onClick={only(onNo)}
        className={`${button} border border-neutral-300 bg-white text-neutral-900 hover:bg-neutral-100`}
      >
        Keep
      </button>
    </span>
  );
}

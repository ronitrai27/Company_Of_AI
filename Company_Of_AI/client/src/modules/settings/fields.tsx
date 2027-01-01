// The building blocks of the settings page: a section, a row in it, and the controls that go in a row.
import { Lock } from "lucide-react";
import { createContext, type ReactNode, useContext, useId } from "react";
import { Dropdown } from "@/modules/agent/Dropdown";

const input =
  "h-10 rounded-xl border border-neutral-300 bg-white text-sm text-neutral-900 outline-none transition-colors focus-within:border-neutral-900 aria-invalid:border-red-500";

/** Title and explanation on the left, its rows in a card on the right: two next to each other on a large screen. */
export function Section({
  title,
  about,
  children,
}: {
  title: string;
  about: string;
  children: ReactNode;
}) {
  return (
    <section className="grid grid-cols-[minmax(240px,20%)_minmax(0,1fr)] gap-12 py-10 first:pt-8 [&+section]:border-t [&+section]:border-neutral-300">
      <div className="pt-1">
        <h2 className="text-[15px] font-semibold text-neutral-900">{title}</h2>
        <p className="mt-2 max-w-80 text-sm leading-relaxed text-pretty text-neutral-600">
          {about}
        </p>
      </div>
      <div className="grid self-start rounded-2xl border border-neutral-300 bg-white min-[1700px]:grid-cols-2">
        {children}
      </div>
    </section>
  );
}

// The control in a row reads its name, hint and error from here
const RowIds = createContext({ label: "", describedBy: "", invalid: false });

export function Row({
  label,
  hint,
  error,
  stacked,
  children,
}: {
  label: string;
  hint: string;
  error?: string;
  /** the control goes under the text, over the whole width */
  stacked?: boolean;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <div
      className={`flex border-neutral-300 px-6 py-5 not-first:border-t min-[1700px]:even:border-l min-[1700px]:nth-2:border-t-0 min-[1700px]:odd:last:col-span-2 ${stacked ? "flex-col gap-4" : "items-center justify-between gap-8"}`}
    >
      <div className="min-w-0">
        <p id={id} className="text-sm font-medium text-neutral-900">
          {label}
        </p>
        <p
          id={`${id}-hint`}
          className="mt-1 text-[13px] leading-relaxed text-pretty text-neutral-600"
        >
          {hint}
        </p>
        {error && (
          <p id={`${id}-error`} className="mt-1.5 text-[13px] text-red-600">
            {error}
          </p>
        )}
      </div>
      <div className={stacked ? "" : "shrink-0"}>
        <RowIds
          value={{
            label: id,
            describedBy: error ? `${id}-hint ${id}-error` : `${id}-hint`,
            invalid: Boolean(error),
          }}
        >
          {children}
        </RowIds>
      </div>
    </div>
  );
}

function useAria() {
  const { label, describedBy, invalid } = useContext(RowIds);
  return {
    "aria-labelledby": label,
    "aria-describedby": describedBy,
    "aria-invalid": invalid || undefined,
  };
}

export function Switch({
  on,
  onChange,
  label,
}: {
  on: boolean;
  onChange: (on: boolean) => void;
  /** names it when it is not in a Row */
  label?: string;
}) {
  const { "aria-invalid": _, ...row } = useAria();
  const aria = label ? { "aria-label": label } : row;
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      {...aria}
      onClick={() => onChange(!on)}
      className={`flex h-6 w-11 cursor-pointer items-center rounded-full p-0.5 outline-none transition-colors focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2 ${
        on ? "bg-neutral-900" : "bg-neutral-300"
      }`}
    >
      <span
        className={`size-5 rounded-full bg-white shadow-sm transition-transform motion-reduce:transition-none ${on ? "translate-x-5" : ""}`}
      />
    </button>
  );
}

/** A number with its unit. An emptied field is NaN until something is typed. */
export function NumberInput({
  value,
  onChange,
  limits: [min, max],
  before,
  after,
}: {
  value: number;
  onChange: (value: number) => void;
  limits: [number, number];
  before?: string;
  after?: string;
}) {
  const aria = useAria();
  return (
    // a label, so a click anywhere in the box lands in the field
    <label
      aria-invalid={aria["aria-invalid"]}
      className={`flex w-40 cursor-text items-center gap-1.5 px-3 ${input}`}
    >
      {before && <span className="text-neutral-600">{before}</span>}
      <input
        type="number"
        inputMode="decimal"
        min={min}
        max={max}
        step={before === "$" ? "any" : 1}
        value={Number.isNaN(value) ? "" : value}
        onChange={(e) => onChange(e.target.valueAsNumber)}
        {...aria}
        className="h-full w-full min-w-0 [appearance:textfield] bg-transparent tabular-nums outline-none [&::-webkit-inner-spin-button]:appearance-none"
      />
      {after && <span className="shrink-0 text-neutral-600">{after}</span>}
    </label>
  );
}

/** A few choices next to each other. Native radio buttons, so the arrow keys work. */
export function Choice<T extends string | number>({
  value,
  onChange,
  options,
  risky,
}: {
  value: T;
  onChange: (value: T) => void;
  options: readonly (readonly [T, string])[];
  /** the choice that turns red when it is chosen */
  risky?: T;
}) {
  const name = useId();
  const { "aria-invalid": _, ...aria } = useAria();
  return (
    <div
      role="radiogroup"
      {...aria}
      className="flex gap-1 rounded-xl bg-neutral-100 p-1"
    >
      {options.map(([id, label]) => (
        <label
          key={id}
          className={`relative flex h-8 cursor-pointer items-center rounded-lg px-3 text-[13px] font-medium whitespace-nowrap text-neutral-600 transition-colors has-checked:shadow-sm has-focus-visible:ring-2 has-focus-visible:ring-neutral-900 ${
            id === risky
              ? "hover:text-red-700 has-checked:bg-red-600 has-checked:text-white"
              : "hover:text-neutral-900 has-checked:bg-white has-checked:text-neutral-900"
          }`}
        >
          <input
            type="radio"
            name={name}
            checked={id === value}
            onChange={() => onChange(id)}
            className="absolute inset-0 cursor-pointer opacity-0"
          />
          {label}
        </label>
      ))}
    </div>
  );
}

/** A list to choose from. `label` names it when its row holds more than one. */
export function Select({
  value,
  onChange,
  options,
  label,
  className,
}: {
  value: string;
  onChange: (value: string) => void;
  options: { id: string; name: string; note?: string }[];
  label?: string;
  className: string;
}) {
  const id = useId();
  const aria = useAria();
  return (
    <div className={`flex ${className}`}>
      <Dropdown
        id={id}
        value={value}
        onChange={onChange}
        options={options}
        aria={label ? { "aria-label": label } : aria}
      />
    </div>
  );
}

export function Lines({
  value,
  onChange,
  placeholder,
}: {
  value: string[];
  onChange: (value: string[]) => void;
  placeholder: string;
}) {
  return (
    <textarea
      rows={4}
      value={value.join("\n")}
      onChange={(e) => onChange(e.target.value.split("\n"))}
      placeholder={placeholder}
      spellCheck={false}
      {...useAria()}
      className={`h-auto w-full resize-y px-3 py-2.5 leading-relaxed placeholder:text-neutral-600 ${input}`}
    />
  );
}

/** A rule nobody can switch off, shown so people know it is there. */
export const AlwaysOn = () => (
  <span className="flex items-center gap-1.5 rounded-full bg-neutral-100 px-3 py-1.5 text-xs font-medium text-neutral-600">
    <Lock className="size-3.5" aria-hidden="true" />
    Always on
  </span>
);

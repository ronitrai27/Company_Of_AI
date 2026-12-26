import { BACKGROUNDS, backgroundImage } from "./backgrounds";

/** Small pictures of every background. Click one to put it behind the office. */
export function BackgroundList({
  background,
  onBackground,
}: {
  /** position in BACKGROUNDS */
  background: number;
  onBackground: (background: number) => void;
}) {
  return (
    <ul className="grid grid-cols-4 gap-1">
      {BACKGROUNDS.map(({ id, name }, i) => (
        <li key={id}>
          <button
            type="button"
            aria-pressed={i === background}
            onClick={() => onBackground(i)}
            className={`group w-full cursor-pointer rounded-xl p-1.5 text-center text-xs font-medium outline-none focus-visible:ring-2 focus-visible:ring-neutral-900 ${
              i === background
                ? "text-neutral-900"
                : "text-neutral-600 hover:text-neutral-900"
            }`}
          >
            <span
              className={`block aspect-[3/2] rounded-lg bg-white bg-cover bg-center ring-offset-2 transition-shadow ${
                i === background
                  ? "ring-2 ring-neutral-900"
                  : "ring-1 ring-neutral-200 group-hover:ring-neutral-400"
              }`}
              style={{ backgroundImage: backgroundImage(i) }}
            />
            <span className="mt-2 block">{name}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

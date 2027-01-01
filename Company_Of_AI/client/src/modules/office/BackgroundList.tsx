import { Upload, X } from "lucide-react";
import {
  BACKGROUNDS,
  type BackgroundId,
  backgroundImage,
  DEFAULT_BACKGROUND,
} from "./backgrounds";
import { useUpload } from "./upload";

/** Small pictures of every background. Click one to put it behind the office. */
export function BackgroundList({
  background,
  onBackground,
  onUpload,
}: {
  background: BackgroundId;
  onBackground: (background: BackgroundId) => void;
  /** open the file picker */
  onUpload: () => void;
}) {
  const uploaded = useUpload((s) => s.url);
  const all: { id: BackgroundId; name: string }[] = [...BACKGROUNDS];
  if (uploaded) all.push({ id: "custom", name: "Yours" });

  return (
    <>
      <ul className="grid grid-cols-4 gap-1">
        {all.map(({ id, name }) => (
          <li key={id} className="relative">
            <button
              type="button"
              aria-pressed={id === background}
              onClick={() => onBackground(id)}
              className={`group w-full cursor-pointer rounded-xl p-1.5 text-center text-xs font-medium outline-none focus-visible:ring-2 focus-visible:ring-neutral-900 ${
                id === background
                  ? "text-neutral-900"
                  : "text-neutral-600 hover:text-neutral-900"
              }`}
            >
              <span
                className={`block aspect-[3/2] rounded-lg bg-white bg-cover bg-center ring-offset-2 transition-shadow ${
                  id === background
                    ? "ring-2 ring-neutral-900"
                    : "ring-1 ring-neutral-300 group-hover:ring-neutral-400"
                }`}
                style={{ backgroundImage: backgroundImage(id, uploaded) }}
              />
              <span className="mt-2 block">{name}</span>
            </button>
            {id === "custom" && (
              <button
                type="button"
                title="Remove your picture"
                aria-label="Remove your picture"
                onClick={() => {
                  useUpload.getState().remove();
                  if (background === "custom") onBackground(DEFAULT_BACKGROUND);
                }}
                className="absolute top-0 right-0 grid size-5 cursor-pointer place-items-center rounded-full border border-neutral-300 bg-white text-neutral-600 outline-none hover:text-neutral-900 focus-visible:ring-2 focus-visible:ring-neutral-900"
              >
                <X className="size-3" aria-hidden="true" />
              </button>
            )}
          </li>
        ))}
      </ul>
      <div className="mt-2 border-t border-neutral-300 px-1.5 pt-3">
        <button
          type="button"
          onClick={onUpload}
          className="flex h-9 w-full cursor-pointer items-center justify-center gap-1.5 rounded-xl border border-neutral-300 text-sm font-medium text-neutral-900 outline-none transition-colors hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900"
        >
          <Upload className="size-4" aria-hidden="true" />
          {uploaded ? "Replace your picture" : "Upload picture"}
        </button>
      </div>
    </>
  );
}

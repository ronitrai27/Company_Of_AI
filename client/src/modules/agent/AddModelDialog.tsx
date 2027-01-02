// "Add custom model": the address of a server that speaks OpenAI's chat format, and the model's name there. The key
// is not typed here: it comes from .env. The model is tried before it is added.
import { Loader2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { addModel } from "./useAgentSettings";

const field =
  "mt-1.5 h-9 w-full rounded-md border border-neutral-300 px-3 text-[13px] text-neutral-900 outline-none placeholder:text-neutral-600 focus:border-neutral-900";
const button =
  "h-9 cursor-pointer rounded-md px-3.5 text-[13px] font-medium outline-none transition-colors focus-visible:ring-2 focus-visible:ring-neutral-900 disabled:cursor-default";

export function AddModelDialog({
  onAdded,
  onClose,
}: {
  onAdded: (id: string) => void;
  onClose: () => void;
}) {
  const [url, setUrl] = useState("https://openrouter.ai/api/v1");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [why, setWhy] = useState(""); // why it was not added
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => dialog.current?.showModal(), []);

  const add = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setWhy("");
    const result = await addModel({ url, name });
    if ("id" in result) return onAdded(result.id);
    setWhy(result.why);
    setBusy(false);
  };

  return (
    <dialog
      ref={dialog}
      aria-labelledby="add-model-title"
      onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && onClose()}
      onKeyDown={(e) => e.key === "Escape" && e.stopPropagation()} // Escape also closes the agent's panel
      className="m-auto w-105 max-w-[calc(100%-2rem)] rounded-2xl bg-white p-0 text-neutral-900 shadow-[0_24px_70px_rgba(0,0,0,0.22)] backdrop:bg-neutral-900/30 backdrop:backdrop-blur-[2px]"
    >
      <form onSubmit={add} className="p-5">
        <h2
          id="add-model-title"
          className="text-base font-semibold tracking-tight"
        >
          Add custom model
        </h2>
        <label className="mt-4 block text-[13px] font-medium">
          URL
          <input
            required
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            className={field}
          />
        </label>
        <label className="mt-3 block text-[13px] font-medium">
          Model name
          <input
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="z-ai/glm-5.3:free"
            spellCheck={false}
            className={field}
          />
        </label>
        <p className="mt-2 text-xs text-neutral-600">
          An OpenRouter address uses OPENROUTER_API_KEY from .env.
        </p>
        {why && (
          <p role="alert" className="mt-2 text-[13px] break-words text-red-600">
            {why}
          </p>
        )}
        <div className="mt-5 flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className={`${button} border border-neutral-300 hover:bg-neutral-100`}
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={busy}
            className={`${button} flex items-center gap-2 bg-neutral-900 text-white hover:bg-neutral-700 disabled:bg-neutral-700`}
          >
            {busy && (
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
            )}
            {busy ? "Trying the model…" : "Add"}
          </button>
        </div>
      </form>
    </dialog>
  );
}

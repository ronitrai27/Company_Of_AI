// The box at the bottom of the panel: write or speak, then send. Speaking only fills in the text, so it can be checked.
import { ArrowUp, Mic, Square } from "lucide-react";
import { useRef, useState } from "react";
import { ModelLogo } from "@/modules/agent/art";
import { modelName } from "@/modules/agent/options";
import type { Teammate } from "@/modules/office/agents";
import { send } from "./send";
import { useSpeech } from "./useSpeech";

const button =
  "grid size-8 cursor-pointer place-items-center rounded-full outline-none transition-colors focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-1 disabled:cursor-default";

export function Composer({
  who,
  model,
  onSent,
}: {
  who: Teammate;
  /** the model the user chose for this agent */
  model: string;
  onSent: () => void;
}) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const id = useRef(""); // of the message in the box: other words are another message
  const before = useRef(""); // what was in the box when the mic went on
  const write = (value: string) => {
    id.current = "";
    setText(value);
  };
  const mic = useSpeech((heard) =>
    write([before.current, heard].filter(Boolean).join(" ")),
  );

  const go = async () => {
    const words = text.trim();
    if (!words || busy) return;
    mic.drop();
    setBusy(true);
    id.current ||= crypto.randomUUID();
    const sent = await send(who, words, id.current);
    setBusy(false);
    if (!sent) return;
    write("");
    onSent();
  };

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        go();
      }}
      className="m-3 mt-2 shrink-0 rounded-2xl border border-neutral-300 bg-white transition-colors focus-within:border-neutral-900"
    >
      <textarea
        aria-label={`Message ${who.name}`}
        placeholder={mic.listening ? "Listening…" : `Message ${who.name}`}
        value={text}
        maxLength={20_000}
        rows={1}
        readOnly={busy}
        onChange={(e) => {
          mic.drop(); // typing takes over from the mic
          write(e.target.value);
        }}
        onKeyDown={(e) => {
          if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing)
            return;
          e.preventDefault();
          go();
        }}
        className="field-sizing-content block max-h-40 min-h-10 w-full resize-none bg-transparent px-3.5 pt-3 pb-1 text-[13px] leading-relaxed text-neutral-900 outline-none placeholder:text-neutral-600"
      />
      <div className="flex items-center gap-1 px-2 pb-2">
        <span
          role="img"
          aria-label={`Model: ${modelName(model)}`}
          className="group relative grid size-8 place-items-center"
        >
          <ModelLogo model={model} />
          <span className="pointer-events-none absolute left-full ml-1 rounded-lg bg-neutral-900 px-2 py-1 text-xs whitespace-nowrap text-white opacity-0 transition-opacity group-hover:opacity-100">
            {modelName(model)}
          </span>
        </span>
        <span className="flex-1" />
        {mic.can && (
          <button
            type="button"
            aria-pressed={mic.listening}
            aria-label={mic.listening ? "Stop listening" : "Speak"}
            title={mic.listening ? "Stop listening" : "Speak"}
            disabled={busy}
            onClick={() => {
              if (mic.listening) return mic.stop();
              before.current = text.trim();
              mic.start();
            }}
            className={`${button} ${mic.listening ? "bg-red-50 text-red-700 hover:bg-red-100" : "text-neutral-900 hover:bg-neutral-100"}`}
          >
            {mic.listening ? (
              <Square className="size-3 fill-current" aria-hidden="true" />
            ) : (
              <Mic className="size-4" aria-hidden="true" />
            )}
          </button>
        )}
        <button
          type="submit"
          aria-label="Send"
          title="Send"
          disabled={busy || !text.trim()}
          className={`${button} bg-neutral-900 text-white hover:bg-neutral-700 disabled:bg-neutral-200 disabled:text-neutral-600`}
        >
          <ArrowUp className="size-4" aria-hidden="true" />
        </button>
      </div>
    </form>
  );
}

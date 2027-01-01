// The small buttons under a message: copy, and thumbs for an answer.
import { Check, Copy, ThumbsDown, ThumbsUp } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

const button =
  "grid size-7 cursor-pointer place-items-center rounded-lg text-neutral-600 outline-none transition-colors hover:bg-neutral-100 hover:text-neutral-900 focus-visible:ring-2 focus-visible:ring-neutral-900";

export function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 1500);
    return () => clearTimeout(timer);
  }, [copied]);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      toast.error("Couldn't copy it.");
    }
  };
  const Icon = copied ? Check : Copy;
  return (
    <button
      type="button"
      onClick={copy}
      aria-label={copied ? "Copied" : "Copy"}
      title={copied ? "Copied" : "Copy"}
      className={button}
    >
      <Icon className="size-3.5" aria-hidden="true" />
    </button>
  );
}

const THUMBS = [
  { name: "Good answer", Icon: ThumbsUp },
  { name: "Bad answer", Icon: ThumbsDown },
];

/** A demo: the choice is not saved anywhere yet. */
export function Thumbs() {
  const [chosen, setChosen] = useState("");
  return THUMBS.map(({ name, Icon }) => (
    <button
      key={name}
      type="button"
      aria-pressed={chosen === name}
      aria-label={name}
      title={name}
      onClick={() => setChosen(chosen === name ? "" : name)}
      className={button}
    >
      <Icon
        className={`size-3.5 ${chosen === name ? "fill-current text-neutral-900" : ""}`}
        aria-hidden="true"
      />
    </button>
  ));
}

// One document while it is read: a light moves over its first page, and a bar shows how far it is.
import { Check, Lock, TriangleAlert, X } from "lucide-react";
import { useState } from "react";
import css from "./doc-row.module.css";
import type { Doc } from "./useDocuments";

export function DocRow({
  doc,
  onRemove,
  onUnlock,
}: {
  doc: Doc;
  onRemove: () => void;
  onUnlock: (password: string) => void;
}) {
  const [password, setPassword] = useState("");
  const reading = doc.state === "reading";
  const part = doc.total ? Math.max(0.06, doc.done / doc.total) : 0.06;

  return (
    <li
      className={`${css.row} flex items-center gap-3 rounded-2xl border border-neutral-300 bg-white p-2.5 pr-2`}
    >
      <span className={`${css.page} ${reading ? css.reading : ""}`}>
        {doc.cover ? (
          // biome-ignore lint/performance/noImgElement: made in this browser a moment ago
          <img src={doc.cover} alt="" className="size-full object-cover" />
        ) : (
          <span className={css.lines} aria-hidden="true">
            <i />
            <i />
            <i />
            <i />
            <i />
          </span>
        )}
        {reading && <span className={css.light} />}
        {doc.state === "done" && (
          <span className={css.stamp}>
            <Check className="size-3.5" strokeWidth={3} aria-hidden="true" />
          </span>
        )}
      </span>

      <div className="min-w-0 flex-1">
        <p className="flex items-center gap-1.5 text-[13px] font-medium text-neutral-900">
          {doc.state === "locked" && (
            <Lock className="size-3.5 shrink-0" aria-hidden="true" />
          )}
          {doc.state === "error" && (
            <TriangleAlert
              className="size-3.5 shrink-0 text-red-600"
              aria-hidden="true"
            />
          )}
          <span className="truncate">{doc.name}</span>
        </p>
        {doc.state === "locked" ? (
          <div className="mt-1.5 flex gap-1.5">
            <input
              type="password"
              aria-label={`Password of ${doc.name}`}
              placeholder={doc.wrong ? "Wrong password, try again" : "Password"}
              autoComplete="off"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onKeyDown={(e) => {
                if (e.key !== "Enter") return;
                e.preventDefault(); // not the whole form
                onUnlock(password);
                setPassword("");
              }}
              className="h-8 min-w-0 flex-1 rounded-lg border border-neutral-300 px-2.5 text-[13px] outline-none placeholder:text-neutral-600 focus:border-neutral-900"
            />
            <button
              type="button"
              onClick={() => {
                onUnlock(password);
                setPassword("");
              }}
              className="h-8 cursor-pointer rounded-lg bg-neutral-900 px-3 text-[13px] font-medium text-white hover:bg-neutral-700"
            >
              Open
            </button>
          </div>
        ) : (
          <p
            className={`mt-0.5 text-xs ${doc.state === "error" ? "text-red-600" : "text-neutral-600"}`}
          >
            {status(doc)}
          </p>
        )}
        {reading && (
          <span className="mt-1.5 block h-1 overflow-hidden rounded-full bg-neutral-200">
            <span
              className={`${css.bar} block h-full rounded-full`}
              style={{ width: `${part * 100}%` }}
            />
          </span>
        )}
      </div>

      <button
        type="button"
        aria-label={`Remove ${doc.name}`}
        title="Remove"
        onClick={onRemove}
        className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-lg text-neutral-600 outline-none transition-colors hover:bg-neutral-100 hover:text-neutral-900 focus-visible:ring-2 focus-visible:ring-neutral-900"
      >
        <X className="size-4" aria-hidden="true" />
      </button>
    </li>
  );
}

function status({ state, problem, done, total, scanning, result }: Doc) {
  if (state === "error") return problem;
  if (state === "done") {
    const missed = result?.unread.length
      ? ` Couldn't read page ${result.unread.slice(0, 5).join(", ")}${result.unread.length > 5 ? "…" : ""}.`
      : "";
    return `${result?.cut ? "Long file: read the first part." : "Read."}${missed}`;
  }
  const what = scanning ? "Reading scanned text" : "Reading";
  return total > 1
    ? `${what}, ${Math.min(done + 1, total)} of ${total}`
    : `${what}…`;
}

// The Vault, opened in the middle of the office: its files, and one of them to read or edit.
import {
  ArrowLeft,
  ChevronRight,
  Download,
  FileText,
  Pencil,
  X,
} from "lucide-react";
import Image from "next/image";
import {
  type ReactNode,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import { itemIn, pictureOf, slotOf } from "@/modules/office/decor";
import { useLook } from "@/modules/office/look";
import { COMPANY_INFO, MAX_CONTENT, type VaultFile } from "./files";
import { Markdown } from "./Markdown";
import { useOfficeDialog } from "./store";

const when = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "medium",
});

const button =
  "h-10 cursor-pointer rounded-xl px-4 text-sm font-medium outline-none transition-colors focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2 disabled:cursor-default disabled:opacity-50";
const dark = `${button} bg-neutral-900 text-white enabled:hover:bg-neutral-700`;
const light = `${button} border border-neutral-300 bg-white text-neutral-900 enabled:hover:bg-neutral-100`;

function downloadFile(file: VaultFile) {
  const blob = new Blob([file.content], {
    type: "text/markdown;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = file.name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

export function VaultDialog({
  start,
  onClose,
}: {
  /** the file to open at once */
  start?: string;
  onClose: () => void;
}) {
  const placed = useLook((s) => s.placed);
  const picture = pictureOf(
    "vault",
    itemIn(slotOf("vault"), placed) ?? "original",
  );
  const [files, setFiles] = useState<VaultFile[] | null>(null);
  const [problem, setProblem] = useState("");
  const [opened, setOpened] = useState(start);
  const [draft, setDraft] = useState<string | null>(null); // null: only reading
  const [saving, setSaving] = useState(false);
  const [leaving, setLeaving] = useState<"list" | "close" | null>(null); // with unsaved changes

  const file = files?.find((f) => f.name === opened);
  const changed = draft !== null && draft !== file?.content;

  const dialog = useRef<HTMLDialogElement>(null);
  const load = useCallback(async () => {
    setProblem("");
    const res = await fetch("/api/vault").catch(() => null);
    if (res?.ok) setFiles(await res.json());
    else setProblem("Couldn't open the Vault.");
  }, []);

  useEffect(() => {
    dialog.current?.showModal();
    load();
  }, [load]);

  // closing or reloading the tab would lose the changes
  useEffect(() => {
    if (!changed) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [changed]);

  function go(to: "list" | "close", sure = false) {
    if (changed && !sure) return setLeaving(to);
    setLeaving(null);
    setDraft(null);
    setProblem("");
    if (to === "close") onClose();
    else setOpened(undefined);
  }

  async function save() {
    if (!file || draft === null) return;
    setSaving(true);
    setProblem("");
    const res = await fetch("/api/vault", {
      method: "PUT",
      body: JSON.stringify({ ...file, content: draft }),
    }).catch(() => null);
    if (res?.ok) {
      const saved: VaultFile = await res.json();
      setFiles(
        (all) => all?.map((f) => (f.name === saved.name ? saved : f)) ?? null,
      );
      setDraft(null);
      useOfficeDialog.getState().noteSave();
    } else
      setProblem(
        res?.status === 409
          ? "This file was changed in another window. Copy your text, then close and open it again."
          : "Couldn't save. Your text is still here, try again.",
      );
    setSaving(false);
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby="vault-title"
      onCancel={(e) => {
        e.preventDefault(); // Escape goes the same way as the close button
        go("close");
      }}
      onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && go("close")}
      onKeyDown={(e) => e.key === "Escape" && e.stopPropagation()}
      className="m-auto w-180 max-w-[calc(100%-2rem)] overflow-hidden rounded-[28px] bg-linear-to-br from-white via-white to-[#eef0fd] p-0 text-neutral-900 shadow-[0_24px_70px_rgba(0,0,0,0.22)] transition duration-200 backdrop:bg-neutral-900/30 backdrop:backdrop-blur-[2px] motion-reduce:transition-none starting:translate-y-2 starting:scale-[0.97] starting:opacity-0"
    >
      <div className="flex max-h-[86vh] flex-col">
        <header className="flex items-center gap-4 border-b border-neutral-300 py-4 pr-5 pl-5">
          <Image src={picture} alt="" width={72} height={72} unoptimized />
          <div className="min-w-0 flex-1">
            <h2
              id="vault-title"
              className="text-xl font-semibold tracking-tight"
            >
              Vault storage
            </h2>
            {files && (
              <p className="mt-0.5 text-sm text-neutral-600">
                {files.length === 1 ? "1 file" : `${files.length} files`}
              </p>
            )}
          </div>
          <button
            type="button"
            aria-label="Close"
            title="Close"
            onClick={() => go("close")}
            className="grid size-9 shrink-0 cursor-pointer place-items-center self-start rounded-xl text-neutral-600 outline-none transition-colors hover:bg-neutral-100 hover:text-neutral-900 focus-visible:ring-2 focus-visible:ring-neutral-900"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        </header>

        {!files ? (
          <div className="grid h-52 place-items-center text-sm text-neutral-600">
            {problem ? (
              <p className="text-center">
                {problem}{" "}
                <button type="button" onClick={load} className="underline">
                  Try again
                </button>
              </p>
            ) : (
              "Opening…"
            )}
          </div>
        ) : file ? (
          <>
            <div className="flex flex-wrap items-center gap-3 px-5 pt-4 pb-3">
              <button
                type="button"
                aria-label="Back to all files"
                title="Back"
                onClick={() => go("list")}
                className="grid size-9 shrink-0 cursor-pointer place-items-center rounded-xl border border-neutral-300 bg-white text-neutral-900 outline-none transition-colors hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900"
              >
                <ArrowLeft className="size-4" aria-hidden="true" />
              </button>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold">{file.name}</p>
                <Updated at={file.updatedAt} />
              </div>
              {draft === null ? (
                <div className="ml-auto flex w-full justify-end gap-2 sm:w-auto">
                  <button
                    type="button"
                    onClick={() => downloadFile(file)}
                    className={`${light} flex items-center gap-2`}
                  >
                    <Download className="size-3.5" aria-hidden="true" />
                    Download
                  </button>
                  <button
                    type="button"
                    onClick={() => setDraft(file.content)}
                    className={`${dark} flex items-center gap-2`}
                  >
                    <Pencil className="size-3.5" aria-hidden="true" />
                    Edit
                  </button>
                </div>
              ) : (
                <>
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => {
                      setDraft(null);
                      setProblem("");
                    }}
                    className={light}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    disabled={saving || !changed || !draft.trim()}
                    onClick={save}
                    className={dark}
                  >
                    {saving ? "Saving…" : "Save"}
                  </button>
                </>
              )}
            </div>
            {leaving ? (
              <Notice>
                <span className="flex-1">You have unsaved changes.</span>
                <button
                  type="button"
                  onClick={() => setLeaving(null)}
                  className={light}
                >
                  Keep editing
                </button>
                <button
                  type="button"
                  onClick={() => go(leaving, true)}
                  className={dark}
                >
                  Discard
                </button>
              </Notice>
            ) : (
              problem && <Notice>{problem}</Notice>
            )}
            <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-5">
              {draft === null ? (
                <article className="rounded-2xl border border-neutral-300 bg-white p-6">
                  <Markdown text={file.content} />
                </article>
              ) : (
                <textarea
                  aria-label={`Text of ${file.name}`}
                  value={draft}
                  maxLength={MAX_CONTENT}
                  onChange={(e) => setDraft(e.target.value)}
                  className="block h-[56vh] w-full resize-none rounded-2xl border border-neutral-300 bg-white p-6 font-mono text-[13px] leading-relaxed outline-none focus:border-neutral-900"
                />
              )}
            </div>
          </>
        ) : files.length ? (
          <ul className="space-y-2 overflow-y-auto p-5">
            {files.map((f) => (
              <li key={f.name}>
                <button
                  type="button"
                  onClick={() => setOpened(f.name)}
                  className="group flex w-full cursor-pointer items-center gap-4 rounded-2xl border border-neutral-300 bg-white p-4 text-left outline-none transition hover:-translate-y-0.5 hover:shadow-[0_8px_24px_rgba(60,70,140,0.12)] focus-visible:ring-2 focus-visible:ring-neutral-900 motion-reduce:transition-none"
                >
                  <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-[#e8ebff] text-[#4a5bd4]">
                    <FileText className="size-5" aria-hidden="true" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-semibold">
                      {f.name}
                    </span>
                    <Updated at={f.updatedAt} />
                  </span>
                  <ChevronRight
                    className="size-4 text-neutral-600 transition-transform group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <div className="flex h-52 flex-col items-center justify-center gap-4">
            <p className="text-sm text-neutral-600">No files yet.</p>
            <button
              type="button"
              onClick={() => useOfficeDialog.getState().show({ is: "welcome" })}
              className={dark}
            >
              Create {COMPANY_INFO}
            </button>
          </div>
        )}
      </div>
    </dialog>
  );
}

const Updated = ({ at }: { at: string }) => (
  <span className="mt-0.5 block text-[13px] text-neutral-600">
    Last updated <time dateTime={at}>{when.format(new Date(at))}</time>
  </span>
);

const Notice = ({ children }: { children: ReactNode }) => (
  <div
    role="alert"
    className="mx-5 mb-3 flex items-center gap-2 rounded-xl border border-neutral-300 bg-amber-50 px-4 py-2.5 text-sm"
  >
    {children}
  </div>
);

// The first thing a new user sees: a few questions about the company. ROX then writes company-info.md
// and puts it in the Vault. Documents are read here in the browser; only their text goes to the server.
import { Check, Minus, Upload } from "lucide-react";
import dynamic from "next/dynamic";
import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import { DocRow } from "@/modules/documents/DocRow";
import { ACCEPT, MAX_FILES } from "@/modules/documents/limits";
import { useDocuments } from "@/modules/documents/useDocuments";
import { Picture } from "@/modules/shell/Picture";
import { COMPANY_INFO, type VaultFile } from "@/modules/vault/files";
import { Markdown } from "@/modules/vault/Markdown";
import { useOfficeDialog } from "@/modules/vault/store";
import {
  cleanLink,
  type Intro,
  MAX_DESCRIPTION,
  MAX_NAME,
  type Step,
} from "./intro";
import { LinkIcon } from "./LinkIcon";
import css from "./welcome.module.css";

// three.js needs the browser
const RoxModel = dynamic(() => import("./RoxModel"), { ssr: false });

const field =
  "w-full rounded-2xl border border-neutral-300 bg-white px-4 text-sm text-neutral-900 outline-none transition-colors placeholder:text-neutral-600 focus:border-neutral-900 aria-invalid:border-red-500";
const primary =
  "h-11 w-full cursor-pointer rounded-2xl bg-neutral-900 text-[15px] font-medium text-white outline-none transition hover:bg-neutral-700 active:scale-[0.99] focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2";
const quiet =
  "h-9 w-full cursor-pointer rounded-xl text-sm font-medium text-neutral-700 outline-none transition-colors hover:text-neutral-900 focus-visible:ring-2 focus-visible:ring-neutral-900";

type Stage = "form" | "working" | "failed" | "done";
type Mark = "waiting" | "busy" | "ok" | "missed";

export function WelcomeDialog({
  onSkip,
  onDone,
  onOpenVault,
}: {
  onSkip: () => void;
  /** company-info.md is saved */
  onDone: () => void;
  onOpenVault: () => void;
}) {
  const [stage, setStage] = useState<Stage>("form");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [link, setLink] = useState("");
  const [checked, setChecked] = useState(false); // errors show after the first try
  const [over, setOver] = useState(false); // a file is held above the upload box
  const [linkMark, setLinkMark] = useState<Mark>("waiting");
  const [writeMark, setWriteMark] = useState<Mark>("waiting");
  const [file, setFile] = useState<VaultFile | null>(null);
  const documents = useDocuments();
  const { docs } = documents;

  const dialog = useRef<HTMLDialogElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const sending = useRef<Intro | null>(null);
  useEffect(() => dialog.current?.showModal(), []);

  const wrong = {
    name: !name.trim(),
    description: !description.trim(),
    link: link.trim() !== "" && !cleanLink(link),
  };

  async function submit() {
    setChecked(true);
    if (wrong.name || wrong.description || wrong.link) return;
    setStage("working");
    sending.current = {
      name,
      description,
      link: link.trim() ? (cleanLink(link) ?? "") : "",
      documents: await documents.finish(),
    };
    await send();
  }

  async function send() {
    setStage("working");
    setLinkMark("busy");
    setWriteMark("waiting");
    try {
      const res = await fetch("/api/company", {
        method: "POST",
        body: JSON.stringify(sending.current),
      });
      if (res.status === 409) return onOpenVault(); // made in another tab
      if (!res.ok || !res.body) throw new Error(`it answered ${res.status}`);
      for await (const step of linesOf(res.body)) {
        if (step.step === "link") setLinkMark(step.ok ? "ok" : "missed");
        if (step.step === "write") setWriteMark("busy");
        if (step.step === "done") return finish(step.file);
        if (step.step === "failed") throw new Error("the model did not answer");
      }
      throw new Error("the answer stopped");
    } catch (error) {
      console.warn("company-info.md was not made:", error);
      setStage("failed");
    }
  }

  async function saveTyped() {
    const res = await fetch("/api/company?typed=1", {
      method: "POST",
      body: JSON.stringify(sending.current),
    }).catch(() => null);
    if (res?.status === 409) onOpenVault();
    else if (res?.ok) finish(await res.json());
  }

  function finish(saved: VaultFile) {
    setWriteMark("ok");
    setFile(saved);
    setStage("done");
    onDone();
    useOfficeDialog.getState().noteSave();
  }

  // Escape does nothing while ROX is busy
  const leave = () => stage !== "working" && onSkip();

  return (
    <dialog
      ref={dialog}
      aria-labelledby="welcome-title"
      onCancel={(e) => {
        e.preventDefault();
        leave();
      }}
      onClose={onSkip}
      onKeyDown={(e) => e.key === "Escape" && e.stopPropagation()}
      className={`${css.card} m-auto max-h-[94vh] w-120 max-w-[calc(100%-2rem)] overflow-x-hidden overflow-y-auto rounded-[32px] p-0 text-neutral-900 shadow-[0_30px_90px_rgba(40,50,110,0.35)] backdrop:bg-[#dfe3f5]/30 backdrop:backdrop-blur-[2px]`}
    >
      <div className="relative">
        <Picture
          src="/welcome/meadow.webp"
          width={1252}
          height={848}
          preload
          className={`${css.meadow} ${stage !== "form" ? css.low : docs.length ? css.small : ""}`}
        />
      </div>

      <div className="relative -mt-6 px-7 pb-6">
        {stage === "form" && (
          <form
            noValidate
            onSubmit={(e) => {
              e.preventDefault();
              submit();
            }}
          >
            <h2
              id="welcome-title"
              className="text-center text-[26px] leading-tight font-semibold tracking-tight"
            >
              Welcome, let's get started!
            </h2>
            <p className="mt-1.5 text-center text-sm text-neutral-600">
              Tell us about your company.
            </p>

            <div className="mt-4 grid gap-3">
              <Field
                label="Name"
                error={checked && wrong.name && "Add a name."}
              >
                {(aria) => (
                  <input
                    {...aria}
                    value={name}
                    maxLength={MAX_NAME}
                    placeholder="Company or project"
                    autoComplete="organization"
                    onChange={(e) => setName(e.target.value)}
                    className={`${field} h-10`}
                  />
                )}
              </Field>
              <Field
                label="Short description"
                error={
                  checked && wrong.description && "Add a short description."
                }
              >
                {(aria) => (
                  <textarea
                    {...aria}
                    value={description}
                    rows={2}
                    maxLength={MAX_DESCRIPTION}
                    placeholder="What do you do, and for whom?"
                    onChange={(e) => setDescription(e.target.value)}
                    className={`${field} block resize-none py-2.5 leading-relaxed`}
                  />
                )}
              </Field>
              <Field
                label="Link"
                optional
                error={checked && wrong.link && "This isn't a web address."}
              >
                {(aria) => (
                  <span className="relative block">
                    <span className="absolute inset-y-0 left-4 grid place-items-center text-neutral-600">
                      <LinkIcon link={link} />
                    </span>
                    <input
                      {...aria}
                      value={link}
                      inputMode="url"
                      placeholder="Website, GitHub or GitLab"
                      autoComplete="url"
                      onChange={(e) => setLink(e.target.value)}
                      className={`${field} h-10 pl-11`}
                    />
                  </span>
                )}
              </Field>

              {docs.length < MAX_FILES && (
                // biome-ignore lint/a11y/noStaticElementInteractions: dropping is extra, the button does the same
                <div
                  onDragOver={(e) => {
                    e.preventDefault();
                    setOver(true);
                  }}
                  onDragLeave={() => setOver(false)}
                  onDrop={(e) => {
                    e.preventDefault();
                    setOver(false);
                    documents.add([...e.dataTransfer.files]);
                  }}
                  className={`${css.upload} ${over ? css.over : ""} flex items-center gap-3.5 rounded-2xl border border-neutral-300 p-3`}
                >
                  <span className={css.sheets} aria-hidden="true">
                    <i />
                    <i />
                    <i />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium">
                      Documents{" "}
                      <span className="font-normal text-neutral-600">
                        (optional)
                      </span>
                    </p>
                    <p className="text-xs text-neutral-600">
                      PDF, DOCX, CSV, TXT or MD
                    </p>
                  </div>
                  <input
                    ref={picker}
                    type="file"
                    multiple
                    accept={ACCEPT}
                    aria-label="Documents"
                    className="hidden"
                    onChange={(e) => {
                      documents.add([...(e.target.files ?? [])]);
                      e.target.value = ""; // the same file can be added again
                    }}
                  />
                  <button
                    type="button"
                    onClick={() => picker.current?.click()}
                    className="flex h-10 cursor-pointer items-center gap-2 rounded-xl bg-neutral-900 px-4 text-sm font-medium text-white outline-none transition-colors hover:bg-neutral-700 focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2"
                  >
                    <Upload className="size-4" aria-hidden="true" />
                    Upload
                  </button>
                </div>
              )}
              <DocList documents={documents} />
            </div>

            <button type="submit" className={`${primary} mt-4`}>
              Continue
            </button>
            <button type="button" onClick={onSkip} className={`${quiet} mt-1`}>
              Skip for now
            </button>
            <p className="mt-1.5 text-center text-xs text-neutral-600">
              🔒 Your files stay on your device.
            </p>
          </form>
        )}

        {(stage === "working" || stage === "failed") && (
          <div className="pt-1">
            <Rox busy={stage === "working"} />
            <h2
              id="welcome-title"
              aria-live="polite"
              className="mt-3 text-center text-2xl font-semibold tracking-tight"
            >
              {stage === "failed"
                ? "That didn't work"
                : "ROX is getting to know you"}
            </h2>
            {stage === "working" ? (
              <div className="mt-5 space-y-2">
                <DocList documents={documents} />
                {link.trim() && (
                  <StepRow
                    mark={linkMark}
                    icon={<LinkIcon link={link} />}
                    text={
                      linkMark === "missed"
                        ? "Couldn't open your link, going on without it"
                        : `Reading ${new URL(cleanLink(link) ?? "https://x.y").host}`
                    }
                  />
                )}
                <StepRow
                  mark={writeMark}
                  icon={<Pen />}
                  text={`Writing ${COMPANY_INFO}`}
                />
              </div>
            ) : (
              <>
                <p className="mt-2 text-center text-sm text-balance text-neutral-600">
                  ROX couldn't write your company file. Nothing you filled in is
                  lost.
                </p>
                <button
                  type="button"
                  onClick={send}
                  className={`${primary} mt-6`}
                >
                  Try again
                </button>
                <button
                  type="button"
                  onClick={saveTyped}
                  className={`${quiet} mt-1`}
                >
                  Save only my name and description
                </button>
              </>
            )}
          </div>
        )}

        {stage === "done" && file && (
          <div className="pt-1">
            <Rox happy />
            <h2
              id="welcome-title"
              className="mt-3 text-center text-2xl font-semibold tracking-tight"
            >
              Hi, I am ROX, your AI manager
            </h2>
            <p className="mx-auto mt-2 max-w-96 text-center text-sm leading-relaxed text-balance text-neutral-600">
              I have saved this as my memory and inside the office Vault. You
              can open it anytime and edit it.
            </p>
            <section
              aria-label={file.name}
              // biome-ignore lint/a11y/noNoninteractiveTabindex: it scrolls, so the keyboard must reach it
              tabIndex={0}
              className={`${css.paper} mt-5 max-h-[34vh] overflow-y-auto rounded-2xl border border-neutral-300 bg-white p-5`}
            >
              <Markdown text={file.content} />
            </section>
            <div className="mt-4 flex gap-2.5">
              <button
                type="button"
                onClick={onOpenVault}
                className="h-11 flex-1 cursor-pointer rounded-2xl border border-neutral-300 bg-white text-[15px] font-medium outline-none transition-colors hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900"
              >
                Open Vault
              </button>
              <button
                type="button"
                onClick={onSkip}
                className={`${primary} flex-1`}
              >
                Start
              </button>
            </div>
          </div>
        )}
      </div>
    </dialog>
  );
}

/** The server's answer, one Step per line. */
async function* linesOf(body: ReadableStream<Uint8Array>) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let rest = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    rest += decoder.decode(value, { stream: true });
    const lines = rest.split("\n");
    rest = lines.pop() ?? "";
    for (const line of lines) yield JSON.parse(line) as Step;
  }
}

function DocList({
  documents,
}: {
  documents: ReturnType<typeof useDocuments>;
}) {
  if (!documents.docs.length) return null;
  return (
    <ul className="space-y-2">
      {documents.docs.map((doc) => (
        <DocRow
          key={doc.id}
          doc={doc}
          onRemove={() => documents.remove(doc.id)}
          onUnlock={(password) => documents.unlock(doc.id, password)}
        />
      ))}
    </ul>
  );
}

function Field({
  label,
  optional,
  error,
  children,
}: {
  label: string;
  optional?: boolean;
  error: string | false;
  children: (aria: {
    id: string;
    "aria-invalid": boolean;
    "aria-describedby"?: string;
  }) => ReactNode;
}) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium">
        {label}{" "}
        {optional && (
          <span className="font-normal text-neutral-600">(optional)</span>
        )}
      </label>
      {children({
        id,
        "aria-invalid": Boolean(error),
        "aria-describedby": error ? `${id}-error` : undefined,
      })}
      {error && (
        <p id={`${id}-error`} className="mt-1 text-xs text-red-600">
          {error}
        </p>
      )}
    </div>
  );
}

/** ROX. While he is busy, pages fly to him. */
const Rox = ({
  busy = false,
  happy = false,
}: {
  busy?: boolean;
  happy?: boolean;
}) => (
  <div className={`${css.rox} ${busy ? css.busy : ""}`}>
    {busy &&
      [0, 1, 2, 3].map((i) => (
        <span
          key={i}
          className={css.flying}
          style={{ "--i": i } as React.CSSProperties}
        />
      ))}
    <div className={css.model}>
      <RoxModel thumbsUp={happy} />
    </div>
  </div>
);

function StepRow({
  mark,
  icon,
  text,
}: {
  mark: Mark;
  icon: ReactNode;
  text: string;
}) {
  return (
    <div
      className={`flex items-center gap-3 rounded-2xl border border-neutral-300 bg-white py-3 pr-4 pl-3 text-[13px] font-medium transition-opacity ${mark === "waiting" ? "opacity-60" : ""}`}
    >
      <span
        className={`${css.tile} ${mark === "busy" ? css.working : ""} grid size-9 shrink-0 place-items-center rounded-xl text-neutral-700`}
      >
        {icon}
      </span>
      <span className="min-w-0 flex-1 truncate">{text}</span>
      {mark === "busy" && (
        <span className={css.dots}>
          <i />
          <i />
          <i />
        </span>
      )}
      {mark === "ok" && (
        <Check
          className="size-4 text-emerald-600"
          strokeWidth={3}
          aria-label="Done"
        />
      )}
      {mark === "missed" && (
        <Minus
          className="size-4 text-amber-600"
          strokeWidth={3}
          aria-hidden="true"
        />
      )}
    </div>
  );
}

/** A pen that writes a line. */
const Pen = () => (
  <svg viewBox="0 0 24 24" className="size-5" fill="none" aria-hidden="true">
    <path
      className={css.ink}
      d="M3 20c3-3 4 1 7-1s3 1 6 0 3 0 5 0"
      stroke="#5b6cf5"
      strokeWidth="2"
      strokeLinecap="round"
      pathLength={1}
    />
    <path
      className={css.pen}
      d="m9 15 1-3.5 8-8 2.5 2.5-8 8L9 15Z"
      fill="#404040"
    />
  </svg>
);

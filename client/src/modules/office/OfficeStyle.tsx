// The whole office at once: ready-made looks, walls, floor, and sharing the design as a code or a file.
import { ArrowLeft, Check, Copy, Download, Share2, Upload } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Picture } from "@/modules/shell/Picture";
import { Choice } from "./Choice";
import { coverOf, pictureOf, SURFACES } from "./decor";
import { useLook } from "./look";
import { LOOKS } from "./looks";
import { fromCode, toCode } from "./officeCode";
import {
  type OfficeDesign,
  parseOfficeDesign,
  serializeOfficeDesign,
} from "./officeDesign";

const MAX_BYTES = 64 * 1024;
const BUTTON =
  "flex h-10 cursor-pointer items-center justify-center gap-2 rounded-xl border border-neutral-300 px-3 text-sm font-medium text-neutral-900 outline-none transition-colors hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900";
const DARK_BUTTON =
  "flex h-10 cursor-pointer items-center justify-center gap-2 rounded-xl bg-neutral-900 px-4 text-sm font-medium text-white outline-none transition-colors hover:bg-neutral-700 focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-2";

/** Puts a design on. The office from before can be taken back. */
function wear(design: OfficeDesign, message: string) {
  const { placed, background, replaceDesign } = useLook.getState();
  if (!replaceDesign(design)) {
    toast.error("Your office is still loading. Try again.");
    return false;
  }
  toast.success(message, {
    id: "design", // a newer one takes the place of an older one
    duration: 10_000,
    position: "top-center", // not over the dialog
    action: {
      label: "Undo",
      onClick: () => replaceDesign({ placed, background }),
    },
  });
  return true;
}

export function OfficeStyle() {
  const [view, setView] = useState<"choose" | "share" | "import">("choose");
  const back = () => setView("choose");
  if (view === "share") return <Share onBack={back} />;
  if (view === "import") return <Import onBack={back} />;
  return (
    <>
      <div className="min-h-0 overflow-y-auto px-4 pb-4">
        <Looks />
        <Surfaces />
      </div>
      <footer className="grid grid-cols-2 gap-2 border-t border-neutral-300 px-4 py-3">
        <button
          type="button"
          onClick={() => setView("share")}
          className={`${BUTTON} whitespace-nowrap`}
        >
          <Share2 className="size-4 shrink-0" aria-hidden="true" />
          Share my office
        </button>
        <button
          type="button"
          onClick={() => setView("import")}
          className={`${BUTTON} whitespace-nowrap`}
        >
          <Upload className="size-4 shrink-0" aria-hidden="true" />
          Import design
        </button>
      </footer>
    </>
  );
}

function Looks() {
  const now = useLook((s) => toCode(s.placed, s.background));
  return (
    <Part title="Ready-made looks">
      <ul className="grid grid-cols-2 gap-2">
        {LOOKS.map(({ id, name, design }) => (
          <Choice
            key={id}
            on={now === toCode(design.placed, design.background ?? "sky")}
            name={name}
            wide
            onClick={() => wear(design, `${name} look is on`)}
          >
            <Picture
              src={`/decor/look_${id}.webp`}
              width={480}
              height={320}
              className="size-full object-cover transition-transform duration-200 group-hover:scale-105 motion-reduce:transition-none"
            />
          </Choice>
        ))}
      </ul>
    </Part>
  );
}

function Surfaces() {
  const { placed, place } = useLook();
  return SURFACES.map((surface) => (
    <Part key={surface.id} title={surface.name}>
      <ul className="grid grid-cols-3 gap-2">
        {surface.items.map(({ id, name }) => (
          <Choice
            key={id}
            on={coverOf(surface.id, placed) === id}
            name={name}
            wide
            onClick={() => place(surface.id, id)}
          >
            <Picture
              src={pictureOf(surface.id, id)}
              width={240}
              height={160}
              className="size-full object-cover transition-transform duration-200 group-hover:scale-105 motion-reduce:transition-none"
            />
          </Choice>
        ))}
      </ul>
    </Part>
  ));
}

function Share({ onBack }: { onBack: () => void }) {
  const { placed, background } = useLook();
  const code = toCode(placed, background);
  const [copied, setCopied] = useState("");

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(code);
    } catch {
      toast.error("Couldn't copy. Select the code and copy it yourself.");
    }
  };
  const saveFile = () => {
    const url = URL.createObjectURL(
      new Blob([serializeOfficeDesign(placed, background)], {
        type: "application/json",
      }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "office-design.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <Page title="Share my office" onBack={onBack}>
      <p className="text-sm text-neutral-600">
        Whoever pastes this code in Import design gets an office that looks like
        yours.
        {background === "custom" &&
          " Your own background picture is not in it."}
      </p>
      <output className="block rounded-xl border border-neutral-300 bg-neutral-100 px-3 py-3 text-center font-mono text-sm font-medium text-neutral-900 select-all">
        {code}
      </output>
      <button type="button" onClick={copy} className={`${DARK_BUTTON} w-full`}>
        {copied === code ? (
          <Check className="size-4" aria-hidden="true" />
        ) : (
          <Copy className="size-4" aria-hidden="true" />
        )}
        {copied === code ? "Copied" : "Copy code"}
      </button>
      <button type="button" onClick={saveFile} className={`${BUTTON} w-full`}>
        <Download className="size-4" aria-hidden="true" />
        Save as a file
      </button>
    </Page>
  );
}

function Import({ onBack }: { onBack: () => void }) {
  const [text, setText] = useState("");
  const [wrong, setWrong] = useState("");
  const picker = useRef<HTMLInputElement>(null);

  const putOn = ({ design, skipped }: ReturnType<typeof parseOfficeDesign>) => {
    const left = skipped
      ? `. Left out: ${skipped} ${skipped === 1 ? "thing" : "things"} this version doesn't have`
      : "";
    if (wear(design, `New design is on${left}`)) onBack();
  };
  const readCode = () => {
    const found = fromCode(text);
    if (found) putOn(found);
    else setWrong("This code is not right. Copy all of it and try again.");
  };
  const readFile = async (file: File) => {
    try {
      if (file.size > MAX_BYTES) throw new Error("too large");
      putOn(parseOfficeDesign(await file.text()));
    } catch {
      setWrong("This file is not an office design. Nothing has changed.");
    }
  };

  return (
    <Page title="Import design" onBack={onBack}>
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          readCode();
        }}
      >
        <label htmlFor="design-code" className="block text-sm text-neutral-600">
          Paste a code. Your furniture, walls, floor and background change to
          that design.
        </label>
        <input
          id="design-code"
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setWrong("");
          }}
          placeholder="AIKYA-"
          autoComplete="off"
          spellCheck={false}
          aria-invalid={wrong !== ""}
          aria-describedby="design-wrong"
          className="h-11 w-full rounded-xl border border-neutral-300 px-3 font-mono text-sm text-neutral-900 uppercase outline-none placeholder:text-neutral-600 focus-visible:border-neutral-900"
        />
        <p
          id="design-wrong"
          role="alert"
          className="text-sm text-red-700 empty:hidden"
        >
          {wrong}
        </p>
        <button
          type="submit"
          disabled={!text.trim()}
          className={`${DARK_BUTTON} w-full disabled:pointer-events-none disabled:opacity-40`}
        >
          Use this design
        </button>
      </form>
      <input
        ref={picker}
        type="file"
        accept=".json,application/json"
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = ""; // the same file can be chosen again
          if (file) readFile(file);
        }}
      />
      <button
        type="button"
        onClick={() => picker.current?.click()}
        className={`${BUTTON} w-full`}
      >
        <Upload className="size-4" aria-hidden="true" />
        Choose a file
      </button>
    </Page>
  );
}

const Part = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="mt-3 first:mt-0">
    <h3 className="mb-2 text-sm font-medium text-neutral-900">{title}</h3>
    {children}
  </section>
);

function Page({
  title,
  onBack,
  children,
}: {
  title: string;
  onBack: () => void;
  children: ReactNode;
}) {
  const back = useRef<HTMLButtonElement>(null);
  useEffect(() => back.current?.focus({ preventScroll: true }), []);
  return (
    <div className="min-h-0 space-y-3 overflow-y-auto px-4 pb-4">
      <button
        ref={back}
        type="button"
        onClick={onBack}
        className="-ml-1.5 flex cursor-pointer items-center gap-1.5 rounded-lg px-1.5 py-1 text-sm font-medium text-neutral-900 outline-none hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        {title}
      </button>
      {children}
    </div>
  );
}

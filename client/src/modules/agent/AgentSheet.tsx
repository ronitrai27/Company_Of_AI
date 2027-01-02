// The panel that slides in from the right when an agent is clicked: who they are, and what you can
// change about them. Give it key={agent id}, so another agent starts with a fresh form.
import {
  AudioLines,
  Brain,
  Check,
  ChevronDown,
  Loader2,
  MessageCircle,
  Plus,
  Volume2,
  X,
} from "lucide-react";
import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import { toast } from "sonner";
import { useActivityPanel } from "@/modules/activity/store";
import type { AgentLook } from "@/modules/office/agents";
import { Picture } from "@/modules/shell/Picture";
import { AddModelDialog } from "./AddModelDialog";
import { ModelLogo, RoleArt, WorkArt } from "./art";
import { ConnectedApps } from "./ConnectedApps";
import { Dropdown } from "./Dropdown";
import { LayoffDialog } from "./LayoffDialog";
import {
  type AgentSettings,
  addedModel,
  cleanName,
  DEPTHS,
  INSTRUCTIONS_MAX,
  MODELS,
  modelName,
  NAME_MAX,
  VOICES,
} from "./options";
import { useModels } from "./useAgentSettings";

const groupOf = (model: string) => {
  if (model.startsWith("claude-")) return "Anthropic models";
  if (model.startsWith("sarvam:")) return "Sarvam Token Factory";
  return model.startsWith("custom:") ? "Custom models" : "OpenAI models";
};
const ADD = "add-model"; // the last row of the list, not a model

export function AgentSheet({
  agent,
  saved,
  onSave,
  onLayOff,
  onClose,
}: {
  agent: AgentLook;
  /** what is stored now (or the defaults) */
  saved: AgentSettings;
  /** resolves to false if it could not be saved */
  onSave: (settings: AgentSettings) => Promise<boolean>;
  /** left out for the Manager, who always stays. Resolves to false if it did not work */
  onLayOff?: () => Promise<boolean>;
  onClose: () => void;
}) {
  const { added, missing } = useModels();
  const modelOptions = [
    ...[
      ...MODELS,
      ...added.map((id) => ({
        id,
        name: modelName(id),
        note: addedModel(id)?.url ?? "",
      })),
    ].map((m) => ({
      ...m,
      group: groupOf(m.id),
      icon: <ModelLogo model={m.id} />,
    })),
    {
      id: ADD,
      name: "Add custom model",
      note: "",
      group: "Custom models",
      icon: <Plus className="size-4 shrink-0" aria-hidden="true" />,
    },
  ];
  /** which of the two is getting a model added */
  const [adding, setAdding] = useState<"model" | "workModel" | null>(null);
  const [advanced, setAdvanced] = useState(false); // the execution model is shown
  const [form, setForm] = useState(saved);
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false); // the layoff dialog is open
  const change = (part: Partial<AgentSettings>) =>
    setForm((f) => ({ ...f, ...part }));
  const choose = (what: "model" | "workModel", id: string) => {
    if (id === ADD) setAdding(what);
    else if (missing[id]) toast.error(`${missing[id]} is missing in .env`);
    else change({ [what]: id });
  };

  const name = cleanName(form.name);
  const dirty = (Object.keys(saved) as (keyof AgentSettings)[]).some(
    (k) => form[k] !== saved[k],
  );

  const showChat = useActivityPanel((s) => s.openChat);
  const openChat = () => {
    onClose(); // the chat opens in the same place
    showChat(agent.id);
  };

  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => panel.current?.focus({ preventScroll: true }), []);

  const save = async () => {
    if (!name) return;
    setBusy(true);
    const next = { ...form, name, instructions: form.instructions.trim() };
    if (await onSave(next)) setForm(next);
    setBusy(false);
  };

  return (
    <div
      ref={panel}
      role="dialog"
      aria-label={`${saved.name}, ${agent.job}`}
      tabIndex={-1}
      className="absolute inset-y-0 right-0 z-30 flex w-122.5 max-w-full flex-col border-l border-neutral-300 bg-white shadow-[-12px_0_40px_rgba(0,0,0,0.08)] outline-none transition duration-300 ease-[cubic-bezier(0.3,0.8,0.3,1)] motion-reduce:transition-none starting:translate-x-full"
    >
      <header className="mx-4 flex items-center gap-2 border-b border-neutral-300 py-3">
        <span
          className="relative size-12 shrink-0 overflow-hidden rounded-full"
          style={{ backgroundColor: `${agent.color}38` }}
        >
          <Picture
            src={`/agents/${agent.id}.webp`}
            width={160}
            height={160}
            className="size-full object-contain"
          />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-base leading-tight font-semibold tracking-tight text-neutral-900">
            {saved.name}
          </h2>
          <p className="truncate text-[13px] text-neutral-600">{agent.job}</p>
        </div>
        {onLayOff && (
          <span className="group relative shrink-0">
            <button
              type="button"
              onClick={() => setAsking(true)}
              aria-describedby="layoff-hint"
              className={`h-8 cursor-pointer rounded-md border border-neutral-300 px-2.5 text-[13px] font-medium text-red-600 transition-colors hover:border-red-300 hover:bg-red-50 ${ring}`}
            >
              Layoff
            </button>
            <span
              id="layoff-hint"
              role="tooltip"
              className="pointer-events-none invisible absolute top-full right-0 z-10 mt-2 w-56 rounded-md bg-neutral-900 px-3 py-2 text-xs leading-relaxed text-white opacity-0 transition-opacity group-focus-within:visible group-focus-within:opacity-100 group-hover:visible group-hover:opacity-100 motion-reduce:transition-none"
            >
              Removes {saved.name} from the office and kills all their tasks.
            </span>
          </span>
        )}
        <button
          type="button"
          onClick={openChat}
          disabled={dirty}
          title={
            dirty ? "Save your changes first" : `See the chat of ${saved.name}`
          }
          className={`flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-md bg-neutral-900 px-2.5 text-[13px] font-medium text-white transition-colors hover:bg-neutral-700 focus-visible:ring-offset-2 disabled:cursor-default disabled:bg-neutral-200 disabled:text-neutral-600 ${ring}`}
        >
          <MessageCircle className="size-4" aria-hidden="true" />
          Open chat
        </button>
        <button
          type="button"
          aria-label="Close"
          title="Close"
          onClick={onClose}
          className={`grid size-8 shrink-0 cursor-pointer place-items-center rounded-md text-neutral-600 transition-colors hover:bg-neutral-100 hover:text-neutral-900 ${ring}`}
        >
          <X className="size-4" aria-hidden="true" />
        </button>
      </header>

      <div className="min-h-0 flex-1 divide-y divide-neutral-300 overflow-y-auto px-4">
        <dl className="py-2">
          <Fact art={<RoleArt />} label="Role" value={agent.job} />
          <Fact art={<WorkArt />} label="Work" value={agent.work} />
        </dl>

        <Section title="Name">
          {(id) => (
            <>
              <input
                id={id}
                value={form.name}
                maxLength={NAME_MAX}
                onChange={(e) => change({ name: e.target.value })}
                aria-invalid={!name}
                className={field}
              />
              {!name && (
                <p className="mt-1.5 text-xs text-red-600">
                  Use letters, numbers and spaces.
                </p>
              )}
            </>
          )}
        </Section>

        <div className="grid grid-cols-2 gap-4">
          <Section
            title="Model"
            icon={<Brain className="size-4" aria-hidden="true" />}
            action={
              <button
                type="button"
                aria-expanded={advanced}
                onClick={() => setAdvanced((open) => !open)}
                className={`flex cursor-pointer items-center gap-0.5 rounded text-xs font-medium text-neutral-600 transition-colors hover:text-neutral-900 ${ring}`}
              >
                Advanced
                <ChevronDown
                  className={`size-3.5 transition-transform duration-200 motion-reduce:transition-none ${advanced ? "rotate-180" : ""}`}
                  aria-hidden="true"
                />
              </button>
            }
          >
            {(id) => (
              <>
                <Dropdown
                  id={id}
                  value={form.model}
                  onChange={(model) => choose("model", model)}
                  options={modelOptions}
                  title="Conversational model"
                  wide
                  corners="rounded-md"
                />
                {advanced && (
                  <>
                    <label
                      htmlFor={`${id}-work`}
                      className="mt-2 mb-1 block text-xs font-medium text-neutral-600"
                    >
                      Execution model
                    </label>
                    <div className="flex">
                      <Dropdown
                        id={`${id}-work`}
                        value={form.workModel}
                        onChange={(id) => choose("workModel", id)}
                        options={[
                          {
                            id: "",
                            name: "Same as conversational model",
                            icon: <ModelLogo model={form.model} />,
                          },
                          ...modelOptions,
                        ]}
                        title="Execution model"
                        wide
                        corners="rounded-md"
                      />
                    </div>
                  </>
                )}
              </>
            )}
          </Section>
          <Section
            title="Voice"
            icon={<AudioLines className="size-4" aria-hidden="true" />}
          >
            {(id) => (
              <div className="flex gap-2">
                <Dropdown
                  id={id}
                  value={form.voice}
                  onChange={(voice) => change({ voice })}
                  options={VOICES}
                  corners="rounded-md"
                />
                <PlayVoice voice={form.voice} name={name} />
              </div>
            )}
          </Section>
        </div>

        {agent.job === "Researcher" && (
          <fieldset className="py-3">
            <legend className="float-left mb-1.5 w-full text-[13px] font-medium text-neutral-900">
              Research mode
            </legend>
            <div className="clear-both grid grid-cols-2 gap-1 rounded-md border border-neutral-300 bg-neutral-50 p-1">
              {DEPTHS.map((d) => (
                <label
                  key={d.id}
                  className="group relative cursor-pointer rounded px-3 py-1.5 transition-colors hover:bg-neutral-100 has-checked:bg-neutral-900 has-focus-visible:ring-2 has-focus-visible:ring-neutral-900 has-focus-visible:ring-offset-2"
                >
                  <input
                    type="radio"
                    name="depth"
                    checked={form.depth === d.id}
                    onChange={() => change({ depth: d.id })}
                    className="absolute inset-0 cursor-pointer opacity-0"
                  />
                  <span className="block text-[13px] font-medium text-neutral-900 group-has-checked:text-white">
                    {d.name}
                  </span>
                  <span className="block text-xs text-neutral-600 group-has-checked:text-neutral-300">
                    {d.note}
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
        )}

        <Section title="System instructions">
          {(id) => (
            <>
              <p className="rounded-md border border-neutral-300 bg-neutral-50 px-3 py-2 text-[13px] leading-relaxed text-neutral-600">
                {agent.persona}
              </p>
              <label
                htmlFor={id}
                className="mt-2 mb-1 block text-xs font-medium text-neutral-600"
              >
                Your extra instructions
              </label>
              <textarea
                id={id}
                value={form.instructions}
                maxLength={INSTRUCTIONS_MAX}
                rows={3}
                placeholder="For example: keep every update under five lines."
                onChange={(e) => change({ instructions: e.target.value })}
                className={`${field} h-auto resize-y py-2 leading-relaxed`}
              />
              <p className="mt-1 text-right text-xs text-neutral-600 tabular-nums">
                {form.instructions.length} / {INSTRUCTIONS_MAX}
              </p>
            </>
          )}
        </Section>

        <ConnectedApps agent={{ ...agent, name: saved.name }} />
      </div>

      <footer className="flex justify-end gap-2 border-t border-neutral-300 px-4 py-3">
        <button
          type="button"
          onClick={onClose}
          className={`h-9 cursor-pointer rounded-md border border-neutral-300 px-3.5 text-[13px] font-medium text-neutral-900 transition-colors hover:bg-neutral-100 ${ring}`}
        >
          Close
        </button>
        <button
          type="button"
          onClick={save}
          disabled={!dirty || !name || busy}
          className={`flex h-9 min-w-28 cursor-pointer items-center justify-center gap-2 rounded-md bg-neutral-900 px-4 text-[13px] font-medium text-white transition-colors hover:bg-neutral-700 disabled:cursor-default disabled:bg-neutral-200 disabled:text-neutral-600 ${ring}`}
        >
          {busy ? (
            <Loader2 className="size-4 animate-spin" aria-hidden="true" />
          ) : (
            !dirty && <Check className="size-4" aria-hidden="true" />
          )}
          {dirty ? "Save changes" : "Saved"}
        </button>
      </footer>

      {adding && (
        <AddModelDialog
          onAdded={(id) => {
            change({ [adding]: id });
            setAdding(null);
          }}
          onClose={() => setAdding(null)}
        />
      )}
      {asking && onLayOff && (
        <LayoffDialog
          agent={{ ...agent, name: saved.name }}
          onLayOff={onLayOff}
          onClose={() => setAsking(false)}
        />
      )}
    </div>
  );
}

const ring = "outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";
const field =
  "h-9 w-full rounded-md border border-neutral-300 bg-white px-3 text-[13px] text-neutral-900 outline-none transition-colors placeholder:text-neutral-600 focus:border-neutral-900";

function Fact({
  art,
  label,
  value,
}: {
  art: ReactNode;
  label: string;
  value: string;
}) {
  return (
    <div className="flex items-center gap-2.5 py-1">
      {art}
      <div className="min-w-0">
        <dt className="text-xs text-neutral-600">{label}</dt>
        <dd className="text-[13px] leading-snug text-neutral-900">{value}</dd>
      </div>
    </div>
  );
}

function Section({
  title,
  icon,
  action,
  children,
}: {
  title: string;
  icon?: ReactNode;
  /** stands at the right of the title */
  action?: ReactNode;
  children: (id: string) => ReactNode;
}) {
  const id = useId();
  return (
    <section className="min-w-0 py-3">
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <label
          htmlFor={id}
          className="flex items-center gap-1.5 text-[13px] font-medium text-neutral-900"
        >
          {icon}
          {title}
        </label>
        {action}
      </div>
      {children(id)}
    </section>
  );
}

/** Says "Hello, my name is ..." in the chosen voice, also before it is saved. */
function PlayVoice({ voice, name }: { voice: string; name: string | null }) {
  const [state, setState] = useState<"idle" | "loading" | "playing">("idle");
  const audio = useRef<HTMLAudioElement | null>(null);
  const request = useRef(0); // a newer click, another voice or closing makes an older answer useless

  const stop = () => {
    request.current++;
    audio.current?.pause();
    if (audio.current) URL.revokeObjectURL(audio.current.src);
    audio.current = null;
    setState("idle");
  };
  // biome-ignore lint/correctness/useExhaustiveDependencies: stop when the choice changes and on close
  useEffect(() => stop, [voice, name]);

  const play = async () => {
    stop();
    const mine = request.current;
    setState("loading");
    try {
      const res = await fetch("/api/agents/voice", {
        method: "POST",
        body: JSON.stringify({ voice, name }),
      });
      if (res.status === 503) {
        if (mine !== request.current) return;
        stop();
        toast.error(
          "Add SARVAM_API_KEY to the .env file and start Aikya again.",
        );
        return;
      }
      if (!res.ok) throw new Error(await res.text());
      const blob = await res.blob();
      if (mine !== request.current) return;
      audio.current = new Audio(URL.createObjectURL(blob));
      audio.current.onended = stop;
      await audio.current.play();
      setState("playing");
    } catch {
      if (mine !== request.current) return;
      stop();
      toast.error("Couldn't play the voice. Try again.");
    }
  };

  return (
    <button
      type="button"
      onClick={state === "idle" ? play : stop}
      disabled={!name}
      aria-label={state === "idle" ? "Play voice" : "Stop voice"}
      title={state === "idle" ? "Play voice" : "Stop voice"}
      className={`grid size-9 shrink-0 cursor-pointer place-items-center rounded-md border transition-colors disabled:cursor-default disabled:opacity-50 ${ring} ${
        state === "playing"
          ? "border-neutral-900 bg-neutral-900 text-white"
          : "border-neutral-300 text-neutral-900 hover:bg-neutral-100"
      }`}
    >
      {state === "loading" ? (
        <Loader2 className="size-4 animate-spin" aria-hidden="true" />
      ) : (
        <Volume2 className="size-4" aria-hidden="true" />
      )}
    </button>
  );
}

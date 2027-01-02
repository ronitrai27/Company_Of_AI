// The team with the user's own settings on top of the defaults, and who is laid off.
// One store, so the office and the activity panel always agree.
import { useEffect } from "react";
import { toast } from "sonner";
import { create } from "zustand";
import { AGENTS, type AgentId } from "@/modules/office/agents";
import {
  type AddedModel,
  type AgentSettings,
  DEFAULT_VOICE,
  DEPTHS,
  MODELS,
} from "./options";

type Models = {
  added: string[];
  /** model -> the key in .env it needs and does not have */
  missing: Record<string, string>;
  fallback: string;
};

type Row = AgentSettings & { id: AgentId; revoked: boolean };
type Saved = Partial<Record<AgentId, Partial<Row>>>;

const useSaved = create<{
  saved: Saved;
  /** "failed": saving from the defaults would overwrite what is stored */
  state: "loading" | "loaded" | "failed";
  /** api/models */
  models: Models;
}>(() => ({
  saved: {},
  state: "loading",
  models: { added: [], missing: {}, fallback: MODELS[0].id },
}));

export const useModels = () => useSaved((s) => s.models);

const loadModels = () =>
  fetch("/api/models")
    .then(async (res) => {
      if (!res.ok) throw new Error(await res.text());
      useSaved.setState({ models: await res.json() });
    })
    .catch(() => toast.error("Couldn't load the models. Reload the page."));

const load = () =>
  fetch("/api/agents")
    .then(async (res) => {
      if (!res.ok) throw new Error(await res.text());
      const rows: Row[] = await res.json();
      useSaved.setState({
        saved: Object.fromEntries(rows.map((r) => [r.id, r])),
        state: "loaded",
      });
    })
    .catch(() => {
      useSaved.setState({ state: "failed" });
      toast.error("Couldn't load your agents. Reload the page.");
    });

const put = (id: AgentId, part: Partial<Row>) =>
  useSaved.setState(({ saved }) => ({
    saved: { ...saved, [id]: { ...saved[id], ...part } },
  }));

const request = (method: "PUT" | "PATCH", body: object) =>
  fetch("/api/agents", { method, body: JSON.stringify(body) }).catch(
    () => null,
  );

const send = async (method: "PUT" | "PATCH", body: object) =>
  (await request(method, body))?.ok ?? false;

/** The id of the added model, or why it could not be added. */
export async function addModel(
  model: AddedModel,
): Promise<{ id: string } | { why: string }> {
  const res = await fetch("/api/models", {
    method: "POST",
    body: JSON.stringify(model),
  }).catch(() => null);
  if (!res?.ok)
    return {
      why:
        res?.status === 422 ? await res.text() : "Couldn't add it. Try again.",
    };
  const { id } = await res.json();
  await loadModels();
  return { id };
}

async function save(id: AgentId, settings: AgentSettings) {
  const res = await request("PUT", { id, ...settings });
  if (!res?.ok) {
    // 422: a model can't be used, and the answer says why
    toast.error(
      res?.status === 422 ? await res.text() : "Couldn't save. Try again.",
    );
    return false;
  }
  put(id, settings);
  toast.success(`${settings.name} is updated.`);
  return true;
}

export function useAgentSettings() {
  const { saved, state, models } = useSaved();
  useEffect(() => {
    load();
    loadModels();
  }, []);

  const team = AGENTS.map((a) => ({
    ...a,
    name: saved[a.id]?.name ?? a.name,
    laidOff: saved[a.id]?.revoked ?? false,
  }));
  const nameOf = (id: AgentId) => team.find((a) => a.id === id)?.name ?? "";

  const settingsOf = (id: AgentId): AgentSettings => ({
    name: nameOf(id),
    voice: saved[id]?.voice ?? DEFAULT_VOICE[id],
    model: saved[id]?.model ?? models.fallback,
    workModel: saved[id]?.workModel ?? "",
    instructions: saved[id]?.instructions ?? "",
    depth: saved[id]?.depth ?? DEPTHS[0].id,
  });

  /** Out of the office, all work stopped. Settings and chats stay, for when they are hired again. */
  const layOff = async (id: AgentId) => {
    const ok = await send("PATCH", { id, revoked: true });
    if (ok) {
      put(id, { revoked: true });
      toast.success(`You laid off ${nameOf(id)}.`);
    } else toast.error(`Couldn't lay off ${nameOf(id)}. Try again.`);
    return ok;
  };

  const hire = async (id: AgentId) => {
    if (await send("PATCH", { id, revoked: false })) {
      put(id, { revoked: false });
      toast.success(`You hired ${nameOf(id)}. Welcome back!`, { id: "hire" });
    } else toast.error(`Couldn't hire ${nameOf(id)}. Try again.`);
  };

  return { team, state, settingsOf, save, layOff, hire };
}

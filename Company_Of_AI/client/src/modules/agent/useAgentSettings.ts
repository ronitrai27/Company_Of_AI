// The team with the user's own settings on top of the defaults, and who is laid off.
// One store, so the office and the activity panel always agree.
import { useEffect } from "react";
import { toast } from "sonner";
import { create } from "zustand";
import { AGENTS, type AgentId } from "@/modules/office/agents";
import { type AgentSettings, DEFAULT_VOICE, MODELS } from "./options";

type Row = AgentSettings & { id: AgentId; revoked: boolean };
type Saved = Partial<Record<AgentId, Partial<Row>>>;

const useSaved = create<{
  saved: Saved;
  /** "failed": saving from the defaults would overwrite what is stored */
  state: "loading" | "loaded" | "failed";
}>(() => ({ saved: {}, state: "loading" }));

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

const send = async (method: "PUT" | "PATCH", body: object) => {
  const res = await fetch("/api/agents", {
    method,
    body: JSON.stringify(body),
  }).catch(() => null);
  return res?.ok ?? false;
};

async function save(id: AgentId, settings: AgentSettings) {
  if (!(await send("PUT", { id, ...settings }))) {
    toast.error("Couldn't save. Try again.");
    return false;
  }
  put(id, settings);
  toast.success(`${settings.name} is updated.`);
  return true;
}

export function useAgentSettings() {
  const { saved, state } = useSaved();
  useEffect(() => {
    load();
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
    model: saved[id]?.model ?? MODELS[0].id,
    instructions: saved[id]?.instructions ?? "",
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

// The team with the user's own settings on top of the defaults.
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { AGENTS, type AgentId } from "@/modules/office/agents";
import { type AgentSettings, DEFAULT_VOICE, MODELS } from "./options";

type Saved = Partial<Record<AgentId, AgentSettings>>;

export function useAgentSettings() {
  const [saved, setSaved] = useState<Saved>({});
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    fetch("/api/agents")
      .then(async (res) => {
        if (!res.ok) throw new Error(await res.text());
        const rows: (AgentSettings & { id: AgentId })[] = await res.json();
        setSaved(Object.fromEntries(rows.map((r) => [r.id, r])));
        setLoaded(true);
      })
      // stays not loaded: saving from defaults would overwrite what is stored
      .catch(() => toast.error("Couldn't load your agents. Reload the page."));
  }, []);

  const team = AGENTS.map((a) => ({ ...a, name: saved[a.id]?.name ?? a.name }));

  const settingsOf = (id: AgentId): AgentSettings => ({
    name: saved[id]?.name ?? AGENTS.find((a) => a.id === id)?.name ?? "",
    voice: saved[id]?.voice ?? DEFAULT_VOICE[id],
    model: saved[id]?.model ?? MODELS[0].id,
    instructions: saved[id]?.instructions ?? "",
  });

  const save = useCallback(async (id: AgentId, settings: AgentSettings) => {
    const res = await fetch("/api/agents", {
      method: "PUT",
      body: JSON.stringify({ id, ...settings }),
    }).catch(() => null);
    if (!res?.ok) {
      toast.error("Couldn't save. Try again.");
      return false;
    }
    setSaved((s) => ({ ...s, [id]: settings }));
    toast.success(`${settings.name} is updated.`);
    return true;
  }, []);

  return { team, loaded, settingsOf, save };
}

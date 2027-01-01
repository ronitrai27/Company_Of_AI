import { Picture } from "@/modules/shell/Picture";
import { type AgentLook, type Hired, SOON, type Teammate } from "./agents";

/** The faces in the bottom bar. The pictures come from infra/blender/build_agents.py. */
export function AgentFaces({
  agents,
  onAgent,
}: {
  agents: AgentLook[];
  onAgent: (agent: AgentLook) => void;
}) {
  return (
    <div className="flex gap-1">
      {agents.map((agent) => (
        <button
          key={agent.id}
          type="button"
          tabIndex={-1}
          title={`${agent.name}, ${agent.job}`}
          aria-label={`${agent.name}, ${agent.job}`}
          onClick={() => onAgent(agent)}
          className="group relative grid size-10 cursor-pointer place-items-center overflow-hidden rounded-lg border border-neutral-300 bg-white outline-none transition-colors hover:border-neutral-900 focus-visible:border-neutral-900 focus-visible:ring-1 focus-visible:ring-neutral-900"
        >
          <Face agent={agent} />
        </button>
      ))}
    </div>
  );
}

/** The whole team, opened with "View all": who works in the office, who can be hired again, who is coming. */
export function TeamList({
  team,
  onAgent,
  onHire,
}: {
  team: Hired[];
  onAgent: (agent: AgentLook) => void;
  onHire: (agent: AgentLook) => void;
}) {
  return (
    <ul className="grid grid-cols-4 gap-1">
      {team.map((agent) => (
        <li key={agent.id}>
          <button
            type="button"
            title={agent.laidOff ? `Hire ${agent.name} again` : undefined}
            onClick={() => (agent.laidOff ? onHire(agent) : onAgent(agent))}
            className={`group cursor-pointer hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900 ${card}`}
          >
            <Person agent={agent} badge={agent.laidOff ? "Hire" : "Active"} />
          </button>
        </li>
      ))}
      {SOON.map((agent) => (
        <li key={agent.id} className={card}>
          <Person agent={agent} badge="Soon" />
        </li>
      ))}
    </ul>
  );
}

const BADGES = {
  Active: "border-emerald-300 bg-emerald-50 text-emerald-800",
  Hire: "border-neutral-900 bg-neutral-900 text-white",
  Soon: "border-neutral-300 bg-white text-neutral-600",
};

const card =
  "flex w-full flex-col items-center rounded-2xl px-1 pt-2 pb-2.5 text-center outline-none transition-colors";

function Person({
  agent,
  badge,
}: {
  agent: Teammate;
  badge: keyof typeof BADGES;
}) {
  return (
    <>
      <span className="relative">
        <span
          className={`relative block size-18 overflow-hidden rounded-2xl transition-[filter,opacity] ${badge === "Hire" ? "opacity-60 grayscale" : ""}`}
          style={{ backgroundColor: `${agent.color}38` }} // the agent's own colour, very light
        >
          <Face agent={agent} />
        </span>
        <span
          className={`absolute -bottom-1.5 left-1/2 -translate-x-1/2 rounded-full border px-2 text-[11px] leading-[18px] font-medium ${BADGES[badge]}`}
        >
          {badge}
        </span>
      </span>
      <span className="mt-2.5 text-sm font-medium text-neutral-900">
        {agent.name}
      </span>
      <span className="text-xs text-neutral-600">{agent.job}</span>
    </>
  );
}

const Face = ({ agent }: { agent: Teammate }) => (
  <Picture
    src={`/agents/${agent.id}.webp`}
    width={160}
    height={160}
    className="size-full object-contain transition-transform duration-200 group-hover:scale-110 motion-reduce:transition-none"
  />
);

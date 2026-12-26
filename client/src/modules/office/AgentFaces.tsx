import Image from "next/image";
import { type AgentLook, SOON, type Teammate } from "./agents";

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
          title={`${agent.name}, ${agent.job}`}
          aria-label={`${agent.name}, ${agent.job}`}
          onClick={() => onAgent(agent)}
          className="group grid size-10 cursor-pointer place-items-center overflow-hidden rounded-lg border border-neutral-300 bg-white outline-none transition-colors hover:border-neutral-900 focus-visible:border-neutral-900 focus-visible:ring-1 focus-visible:ring-neutral-900"
        >
          <Face agent={agent} />
        </button>
      ))}
    </div>
  );
}

/** The whole team, opened with "View all": first who works in the office, then who is coming. */
export function TeamList({
  agents,
  onAgent,
}: {
  agents: AgentLook[];
  onAgent: (agent: AgentLook) => void;
}) {
  return (
    <ul className="grid grid-cols-4 gap-1">
      {agents.map((agent) => (
        <li key={agent.id}>
          <button
            type="button"
            onClick={() => onAgent(agent)}
            className={`group cursor-pointer hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900 ${card}`}
          >
            <Person agent={agent} />
          </button>
        </li>
      ))}
      {SOON.map((agent) => (
        <li key={agent.id} className={card}>
          <Person agent={agent} soon />
        </li>
      ))}
    </ul>
  );
}

const card =
  "flex w-full flex-col items-center rounded-2xl px-1 pt-2 pb-2.5 text-center outline-none transition-colors";

function Person({ agent, soon }: { agent: Teammate; soon?: boolean }) {
  return (
    <>
      <span className="relative">
        <span
          className="block size-18 overflow-hidden rounded-2xl"
          style={{ backgroundColor: `${agent.color}38` }} // the agent's own colour, very light
        >
          <Face agent={agent} />
        </span>
        {soon && (
          <span className="absolute -bottom-1.5 left-1/2 -translate-x-1/2 rounded-full border border-neutral-300 bg-white px-2 text-[11px] leading-[18px] font-medium text-neutral-600">
            Soon
          </span>
        )}
      </span>
      <span className="mt-2.5 text-sm font-medium text-neutral-900">
        {agent.name}
      </span>
      <span className="text-xs text-neutral-600">{agent.job}</span>
    </>
  );
}

const Face = ({ agent }: { agent: Teammate }) => (
  <Image
    src={`/agents/${agent.id}.webp`}
    alt=""
    width={160}
    height={160}
    unoptimized
    className="size-full object-contain transition-transform duration-200 group-hover:scale-110 motion-reduce:transition-none"
  />
);

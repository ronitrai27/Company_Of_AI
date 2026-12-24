import {
  Hand,
  ImageIcon,
  type LucideIcon,
  Maximize,
  Minimize,
  RotateCcw,
  RotateCw,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { AgentFaces } from "./AgentFaces";
import type { AgentLook } from "./agents";
import type { ZoomTo } from "./Camera";

/** The floating bar under the office: the team, the room we are in, from which side, how close, what is behind. */
export default function ViewControls({
  agents,
  onAgent,
  name,
  angle,
  full,
  onFull,
  onAngle,
  onZoom,
  hand,
  onHand,
  background,
  onBackground,
}: {
  agents: AgentLook[];
  onAgent: (agent: AgentLook) => void;
  /** of the room */
  name: string;
  angle: number;
  full: boolean;
  onFull: (full: boolean) => void;
  onAngle: (angle: number) => void;
  onZoom: (to: ZoomTo["to"]) => void;
  /** on: dragging moves the room */
  hand: boolean;
  onHand: (hand: boolean) => void;
  /** name of the picture behind the room */
  background: string;
  onBackground: () => void;
}) {
  return (
    // in a small window the bar moves left, so it does not cover the RoomCards
    <div
      className={`pointer-events-none absolute inset-x-0 bottom-4 flex justify-center px-2 ${full ? "" : "max-[1500px]:pr-66"}`}
    >
      <div
        role="toolbar"
        aria-label="Office view"
        className="pointer-events-auto flex items-center gap-0.5 rounded-2xl border border-neutral-300 bg-white/90 p-1 backdrop-blur"
      >
        <AgentFaces agents={agents} onAgent={onAgent} />
        <Line />
        {/* a small window has no space for the name; the RoomCards show it too */}
        <span className="flex items-center text-sm font-medium whitespace-nowrap text-neutral-900 max-[1300px]:hidden">
          <span className="px-3">{name}</span>
          <Line />
        </span>
        {/* full view has one side only: straight from the front */}
        {!full && (
          <>
            <Tool
              icon={RotateCcw}
              label="View from the left"
              on={angle === 1}
              onClick={() => onAngle(1)}
            />
            <Tool
              icon={RotateCw}
              label="View from the right"
              on={angle === 0}
              onClick={() => onAngle(0)}
            />
            <Line />
          </>
        )}
        <Tool
          icon={Hand}
          label="Move the room by dragging"
          on={hand}
          onClick={() => onHand(!hand)}
        />
        <Tool icon={ZoomOut} label="Zoom out" onClick={() => onZoom("out")} />
        <Tool icon={ZoomIn} label="Zoom in" onClick={() => onZoom("in")} />
        <Tool
          icon={full ? Minimize : Maximize}
          label={full ? "Leave full view" : "Full view"}
          onClick={() => onFull(!full)}
        />
        <Line />
        <Tool
          icon={ImageIcon}
          label={`Change background (now ${background})`}
          onClick={onBackground}
        />
      </div>
    </div>
  );
}

const Line = () => <span className="mx-1 h-5 w-px bg-neutral-300" />;

/** `on` marks a choice (angle, hand). Buttons without it just do something. */
function Tool({
  icon: Icon,
  label,
  on,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  on?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      aria-pressed={on}
      onClick={onClick}
      className={`grid size-9 cursor-pointer place-items-center rounded-xl outline-none transition-colors focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-offset-1 ${
        on
          ? "bg-neutral-900 text-white"
          : "text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900"
      }`}
    >
      <Icon className="size-[18px]" aria-hidden="true" />
    </button>
  );
}

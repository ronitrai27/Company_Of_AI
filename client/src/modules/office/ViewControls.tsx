import {
  ChevronLeft,
  Hand,
  ImageIcon,
  type LucideIcon,
  Maximize,
  Minimize,
  RotateCcw,
  RotateCw,
  Sofa,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import {
  type KeyboardEvent,
  type MouseEvent,
  type ReactNode,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { MicButton } from "@/modules/voice/MicButton";
import { AgentFaces, TeamList } from "./AgentFaces";
import type { AgentLook, Hired } from "./agents";
import { BackgroundList } from "./BackgroundList";
import type { BackgroundId } from "./backgrounds";
import type { ZoomTo } from "./Camera";
import { useUpload } from "./upload";

/** The floating bar under the office. Closed it is only full view, zoom and background; the arrow slides
 *  out the rest: the team, the room we are in, from which side, moving and decor. */
export default function ViewControls({
  team,
  onAgent,
  onHire,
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
  decor,
  onDecor,
}: {
  team: Hired[];
  onAgent: (agent: AgentLook) => void;
  /** someone who was laid off comes back */
  onHire: (agent: AgentLook) => void;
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
  background: BackgroundId;
  onBackground: (background: BackgroundId) => void;
  /** the dialog for changing plants, paintings and furniture is open */
  decor: boolean;
  onDecor: () => void;
}) {
  const [wide, setWide] = useState(false);
  const [popup, setPopup] = useState<"team" | "backgrounds" | null>(null);
  // outside the popup: the popup closes while the file picker is open
  const picker = useRef<HTMLInputElement>(null);
  const toolbar = useRef<HTMLDivElement>(null);
  const tabStop = useRef<HTMLButtonElement | null>(null);
  const popupTrigger = useRef<HTMLButtonElement | null>(null);

  const toggle = (
    which: "team" | "backgrounds",
    trigger: HTMLButtonElement,
  ) => {
    popupTrigger.current = trigger;
    setPopup(popup === which ? null : which);
  };

  const setTabStop = (
    bar: HTMLDivElement,
    preferred: HTMLButtonElement | null,
  ) => {
    const buttons = Array.from(bar.querySelectorAll("button"));
    const available = buttons.filter(canFocusTool);
    const active =
      available.find((button) => button === preferred) ?? available[0] ?? null;
    tabStop.current = active;
    for (const button of buttons) button.tabIndex = button === active ? 0 : -1;
  };

  // Reconcile the tab stop when a button is removed or becomes inert.
  useLayoutEffect(() => {
    if (toolbar.current) setTabStop(toolbar.current, tabStop.current);
  });

  const moveFocus = (event: KeyboardEvent<HTMLDivElement>) => {
    if (!(event.target instanceof HTMLButtonElement)) return;
    const buttons = Array.from(
      event.currentTarget.querySelectorAll("button"),
    ).filter(canFocusTool);
    const index = buttons.indexOf(event.target);
    if (index === -1) return;

    let next: number;
    switch (event.key) {
      case "ArrowLeft":
        next = (index + buttons.length - 1) % buttons.length;
        break;
      case "ArrowRight":
        next = (index + 1) % buttons.length;
        break;
      case "Home":
        next = 0;
        break;
      case "End":
        next = buttons.length - 1;
        break;
      default:
        return;
    }

    event.preventDefault();
    buttons[next].focus();
  };

  return (
    // centred; only the open bar in a smaller window moves left, so it does not cover the RoomCards
    <div
      className={`pointer-events-none absolute inset-x-0 bottom-4 flex justify-center transition-[padding] duration-400 ease-[cubic-bezier(0.3,0.8,0.3,1)] motion-reduce:transition-none ${
        wide && !full ? "max-[1330px]:pr-40" : ""
      }`}
    >
      {/* biome-ignore lint/a11y/noStaticElementInteractions: only listens for Escape and for focus leaving */}
      <div
        className="pointer-events-auto relative"
        onBlur={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) setPopup(null);
        }}
        onKeyDown={(e) => {
          if (e.key !== "Escape" || !popup) return;
          e.stopPropagation(); // Escape also leaves full view
          setPopup(null);
          popupTrigger.current?.focus();
        }}
      >
        {popup === "team" && (
          <Popup title="Your team" className="left-0 w-120">
            <TeamList
              team={team}
              onAgent={(agent) => {
                setPopup(null);
                onAgent(agent);
              }}
              onHire={onHire}
            />
          </Popup>
        )}
        {popup === "backgrounds" && (
          <Popup title="Background" className="right-0 w-92">
            <BackgroundList
              background={background}
              onBackground={onBackground}
              onUpload={() => picker.current?.click()}
            />
          </Popup>
        )}

        <input
          ref={picker}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          hidden
          onChange={async (e) => {
            const file = e.target.files?.[0];
            e.target.value = ""; // the same file can be chosen again
            if (file && (await useUpload.getState().add(file)))
              onBackground("custom");
          }}
        />

        <div
          ref={toolbar}
          role="toolbar"
          aria-label="Office view"
          onFocus={(event) => {
            if (event.target instanceof HTMLButtonElement)
              setTabStop(event.currentTarget, event.target);
          }}
          onKeyDown={moveFocus}
          className="flex items-center rounded-2xl border border-neutral-300 bg-white/90 p-1 backdrop-blur"
        >
          {/* a grid column can slide from 0 to exactly as wide as its content */}
          <div
            id="more-tools"
            inert={!wide}
            className={`grid transition-[grid-template-columns,opacity] duration-400 ease-[cubic-bezier(0.3,0.8,0.3,1)] motion-reduce:transition-none ${
              wide ? "grid-cols-[1fr]" : "grid-cols-[0fr] opacity-0"
            }`}
          >
            <div className="flex min-w-0 items-center justify-end gap-0.5 overflow-hidden *:shrink-0">
              <button
                type="button"
                tabIndex={-1}
                aria-expanded={popup === "team"}
                onClick={(event) => toggle("team", event.currentTarget)}
                className={`mr-1 h-10 cursor-pointer rounded-xl px-3 text-sm font-medium whitespace-nowrap text-neutral-900 outline-none transition-colors hover:bg-neutral-100 focus-visible:bg-neutral-200 ${
                  popup === "team" ? "bg-neutral-100" : ""
                }`}
              >
                View all
              </button>
              {/* the others are behind "View all" */}
              <AgentFaces
                agents={team.filter((a) => !a.laidOff).slice(0, 3)}
                onAgent={onAgent}
              />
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
              <Line />
              {/* with its name, so people find out that the office can be changed */}
              <button
                type="button"
                title="Change walls, floor, plants, paintings and furniture"
                tabIndex={-1}
                aria-expanded={decor}
                onClick={() => {
                  setPopup(null);
                  onDecor();
                }}
                className={`flex h-9 cursor-pointer items-center gap-1.5 rounded-xl px-3 text-sm font-medium outline-none transition-colors focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-inset ${
                  decor
                    ? "bg-neutral-900 text-white focus-visible:ring-neutral-400"
                    : "text-neutral-900 hover:bg-neutral-100"
                }`}
              >
                <Sofa className="size-[18px]" aria-hidden="true" />
                Decor
              </button>
              <Line />
            </div>
          </div>

          <div className="flex items-center gap-0.5">
            <MicButton />
            <Tool
              icon={full ? Minimize : Maximize}
              label={full ? "Leave full view" : "Full view"}
              tabIndex={0}
              onClick={() => onFull(!full)}
            />
            <Tool
              icon={ZoomOut}
              label="Zoom out"
              onClick={() => onZoom("out")}
            />
            <Tool icon={ZoomIn} label="Zoom in" onClick={() => onZoom("in")} />
            <Tool
              icon={ImageIcon}
              label="Change background"
              expanded={popup === "backgrounds"}
              onClick={(event) => toggle("backgrounds", event.currentTarget)}
            />
            <Line />
            <Tool
              icon={ChevronLeft}
              label={wide ? "Show fewer tools" : "Show all tools"}
              expanded={wide}
              controls="more-tools"
              turned={wide}
              onClick={() => {
                setPopup(null);
                setWide(!wide);
              }}
            />
          </div>
        </div>
      </div>
    </div>
  );
}

const canFocusTool = (button: HTMLButtonElement) =>
  !button.disabled && !button.closest("[inert], [hidden]");

/** A small window above the bar. It can take the focus, so a click inside does not count as leaving. */
const Popup = ({
  title,
  className,
  children,
}: {
  title: string;
  className: string;
  children: ReactNode;
}) => (
  <section
    aria-label={title}
    tabIndex={-1}
    className={`absolute bottom-full z-10 mb-3 origin-bottom rounded-3xl border border-neutral-300 bg-white p-3 outline-none transition duration-200 motion-reduce:transition-none starting:translate-y-2 starting:scale-[0.98] starting:opacity-0 ${className}`}
  >
    <h2 className="px-1.5 pt-0.5 pb-2 text-sm font-medium text-neutral-900">
      {title}
    </h2>
    {children}
  </section>
);

const Line = () => <span className="mx-1 h-5 w-px shrink-0 bg-neutral-300" />;

/** `on` marks a choice (angle, hand), `expanded` a button that opens something. Others just do something. */
function Tool({
  icon: Icon,
  label,
  on,
  expanded,
  controls,
  turned,
  tabIndex = -1,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  on?: boolean;
  expanded?: boolean;
  /** id of what it opens */
  controls?: string;
  /** the icon points the other way */
  turned?: boolean;
  tabIndex?: number;
  onClick: (event: MouseEvent<HTMLButtonElement>) => void;
}) {
  return (
    <button
      type="button"
      tabIndex={tabIndex}
      title={label}
      aria-label={label}
      aria-pressed={on}
      aria-expanded={expanded}
      aria-controls={controls}
      onClick={onClick}
      className={`grid size-9 cursor-pointer place-items-center rounded-xl outline-none transition-colors focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-inset ${
        on
          ? "bg-neutral-900 text-white focus-visible:ring-neutral-400"
          : "text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900"
      }`}
    >
      <Icon
        className={`size-[18px] transition-transform duration-400 motion-reduce:transition-none ${turned ? "rotate-180" : ""}`}
        aria-hidden="true"
      />
    </button>
  );
}

// In the bar below the office: shows that the browser listens for a name (green dot), and stops or starts that.
// On a call it is the mic of the call.
import { useAgentSettings } from "@/modules/agent/useAgentSettings";
import { MANAGER } from "@/modules/office/agents";
import { mute } from "./call";
import { MicIcon } from "./MicIcon";
import { useVoice } from "./store";

export function MicButton() {
  const { can, on, setOn, call } = useVoice();
  const { team } = useAgentSettings();
  const boss = team.find((a) => a.id === MANAGER) ?? team[0];
  if (!can) return null;
  const open = call ? !call.muted : on;
  const what = call
    ? open
      ? "Mute"
      : "Turn your mic on"
    : open
      ? `Listening. Say “Hey ${boss.name}” or click an agent. Click here to stop`
      : "Not listening. Click to call agents by name";

  return (
    <button
      type="button"
      tabIndex={-1} // the toolbar has one Tab stop, the arrow keys reach this
      aria-pressed={open}
      aria-label={call ? "Your mic in the call" : "Listen for names"}
      title={what}
      onClick={() => (call ? mute(open) : setOn(!on))}
      className="relative grid size-9 cursor-pointer place-items-center rounded-xl text-neutral-600 outline-none transition-colors hover:bg-neutral-100 hover:text-neutral-900 focus-visible:ring-2 focus-visible:ring-neutral-900 focus-visible:ring-inset"
    >
      <MicIcon off={!open} live={call !== null} className="size-5" />
      {open && !call && (
        <span
          aria-hidden="true"
          className="absolute top-1.5 right-1.5 size-1.5 rounded-full bg-emerald-600"
        />
      )}
    </button>
  );
}

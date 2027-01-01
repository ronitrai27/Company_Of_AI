// Sends one message to an agent, into the open chat with it.
import { toast } from "sonner";
import type { Teammate } from "@/modules/office/agents";

/** `id` belongs to this text: sent again after a lost connection, it is still one message. */
export async function send(who: Teammate, text: string, id: string) {
  const res = await fetch("/api/messages", {
    method: "POST",
    body: JSON.stringify({
      id,
      agent: who.id,
      text,
      timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    }),
  }).catch(() => null);
  if (res?.ok) return true;
  toast.error(
    res?.status === 409
      ? `${who.name} is laid off. Hire them again under View all in the office.`
      : "Couldn't send it. Try again.",
  );
  return false;
}

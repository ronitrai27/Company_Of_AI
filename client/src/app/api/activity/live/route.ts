// GET: the chat answer the logged in user is waiting for, again after every change (server-sent events).
// And the newest background work that is done, and the newest file in the Vault. Contract: Live, Finished and Filed in shared/activity.schema.json
import type { NextRequest } from "next/server";
import { type Change, onChanges } from "@/modules/activity/changes";
import {
  loadFiled,
  loadFinished,
  loadLive,
  loadTaken,
} from "@/modules/activity/server";
import { type EventStream, eventStream } from "@/modules/activity/sse";
import { owner } from "@/modules/auth/session";

const TOGETHER_MS = 100; // changes this close to each other are read in one go

export async function GET(request: NextRequest) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  return eventStream(request.signal, (stream) => follow(me, stream));
}

type Me = NonNullable<Awaited<ReturnType<typeof owner>>>;

async function follow(me: Me, { send, close }: EventStream) {
  let open = true;
  let reading = false;
  let again = false;
  let shown: string | undefined; // the run in the badge
  let timer: NodeJS.Timeout | undefined;

  const readSoon = () => {
    again = true;
    if (!open || reading || timer) return;
    timer = setTimeout(read, TOGETHER_MS);
  };
  async function read() {
    timer = undefined;
    again = false;
    reading = true;
    try {
      const [live, finished, filed, taken] = await Promise.all([
        loadLive(me),
        loadFinished(me),
        loadFiled(me),
        loadTaken(me),
      ]);
      shown = live?.run.id;
      send("live", live);
      send("filed", filed); // first: carrying the file comes before the jump
      send("finished", finished);
      send("taken", taken);
    } catch (error) {
      console.error("live stream", error);
      return close();
    }
    reading = false;
    if (again) readSoon();
  }
  // Steps of other work (a long background job) don't need a read
  const onChange = ({ run, agent }: Change) => {
    if (agent || run === shown) readSoon();
  };

  const stopListening = await onChanges({
    tenant: me.tenantId,
    onChange,
    onGap: readSoon,
  });
  await read();
  return () => {
    open = false;
    clearTimeout(timer);
    stopListening();
  };
}

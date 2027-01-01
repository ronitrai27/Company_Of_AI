// GET ?agent=rox[&session=<id>]: what this agent did, and then every change, live (server-sent events).
// The browser's EventSource connects again by itself, and every connection starts with a full snapshot.
import type { NextRequest } from "next/server";
import { z } from "zod";
import { type Change, onChanges } from "@/modules/activity/changes";
import {
  loadChanges,
  loadSnapshot,
  type StepKey,
  type View,
} from "@/modules/activity/server";
import { type EventStream, eventStream } from "@/modules/activity/sse";
import type { Words } from "@/modules/activity/types";
import { owner } from "@/modules/auth/session";
import { AGENTS } from "@/modules/office/agents";

const TOGETHER_MS = 100; // changes this close to each other are read in one go

export async function GET(request: NextRequest) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const query = request.nextUrl.searchParams;
  const agent = AGENTS.find((a) => a.id === query.get("agent"))?.id;
  const session = z.uuid().nullable().safeParse(query.get("session"));
  if (!agent || !session.success)
    return new Response("invalid view", { status: 400 });

  return eventStream(request.signal, (stream) =>
    follow({ ...me, agent, session: session.data }, stream),
  );
}

async function follow(view: View, { send, close }: EventStream) {
  let open = true;
  let reading = true; // the snapshot comes first
  let readAll = false;
  let timer: NodeJS.Timeout | undefined;
  const runs = new Set<string>();
  const shown = new Set<string>(); // the runs this panel may see. Words of any other run are not for it
  const steps = new Map<string, StepKey>();

  const readSoon = () => {
    if (!open || reading || timer) return;
    timer = setTimeout(read, TOGETHER_MS);
  };
  async function read() {
    timer = undefined;
    reading = true;
    try {
      if (readAll) {
        readAll = false;
        runs.clear();
        steps.clear();
        const all = await loadSnapshot(view);
        for (const run of all.runs) shown.add(run.id);
        send("snapshot", all);
      } else {
        const [ids, keys] = [[...runs], [...steps.values()]];
        runs.clear();
        steps.clear();
        const changed = await loadChanges(view, ids, keys);
        for (const run of changed.runs) {
          shown.add(run.id);
          send("run", run);
        }
        for (const step of changed.steps) send("step", step);
        if (changed.agents) send("agents", changed.agents);
      }
    } catch (error) {
      console.error("activity stream", error);
      return close(); // the browser connects again and gets a snapshot
    }
    reading = false;
    if (readAll || runs.size || steps.size) readSoon();
  }
  const onChange = ({ run, turn, place }: Change) => {
    if (turn === undefined || place === undefined) runs.add(run);
    else steps.set(`${run}:${turn}:${place}`, { run, turn, place });
    readSoon();
  };
  // At once, without reading anything: this is what makes an answer appear word by word
  const onWords = (words: Words) => {
    if (open && shown.has(words.run)) send("words", words);
  };
  const onGap = () => {
    readAll = true;
    readSoon();
  };

  // Listen first, read after: a change in between comes twice, which is fine, and never not at all
  const stopListening = await onChanges({
    tenant: view.tenantId,
    onChange,
    onWords,
    onGap,
  });
  readAll = true;
  await read();
  return () => {
    open = false;
    clearTimeout(timer);
    stopListening();
  };
}

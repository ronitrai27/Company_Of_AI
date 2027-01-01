// GET: the whiteboard, and again after every change of a card (server-sent events).
// Contract: Board in shared/board.schema.json
import type { NextRequest } from "next/server";
import { onChanges } from "@/modules/activity/changes";
import { eventStream } from "@/modules/activity/sse";
import { owner } from "@/modules/auth/session";
import { loadBoard } from "@/modules/board/server";

const TOGETHER_MS = 100; // cards written this close to each other are read in one go

export async function GET(request: NextRequest) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  return eventStream(request.signal, async ({ send, close }) => {
    let timer: NodeJS.Timeout | undefined;
    // One read after the other, so an old board can never come after a newer one
    let last = Promise.resolve();
    const read = () => {
      timer = undefined;
      last = last
        .then(async () => send("board", await loadBoard(me.tenantId)))
        .catch((error) => {
          console.error("board stream", error);
          close(); // the browser connects again
        });
      return last;
    };
    const readSoon = () => {
      timer ??= setTimeout(read, TOGETHER_MS);
    };
    const stopListening = await onChanges({
      tenant: me.tenantId,
      onCard: readSoon,
      onGap: readSoon,
    });
    await read();
    return () => {
      clearTimeout(timer);
      stopListening();
    };
  });
}

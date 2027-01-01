// Server only. The plumbing of a server-sent event stream: sending, keeping it alive, and closing it once.
const ALIVE_MS = 25_000; // something has to come now and then, or proxies hang up
const LONGEST_MS = 15 * 60_000; // then the browser connects again, which checks the login again

export type EventStream = {
  send: (event: string, data: unknown) => void;
  close: () => void;
};

/** `start` begins sending, and returns how to stop whatever it began. */
export function eventStream(
  gone: AbortSignal,
  start: (stream: EventStream) => Promise<() => void>,
) {
  const encoder = new TextEncoder();
  let close = () => {};

  const body = new ReadableStream<Uint8Array>({
    async start(stream) {
      let open = true;
      let stop = () => {};
      const write = (text: string) => {
        if (open) stream.enqueue(encoder.encode(text));
      };
      close = () => {
        if (!open) return;
        open = false;
        clearInterval(alive);
        clearTimeout(longest);
        stop();
        try {
          stream.close();
        } catch {} // the browser closed it first
      };
      const alive = setInterval(() => write(": alive\n\n"), ALIVE_MS);
      const longest = setTimeout(() => close(), LONGEST_MS);
      gone.addEventListener("abort", close);

      try {
        const started = await start({
          send: (event, data) =>
            write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`),
          close: () => close(),
        });
        if (open) stop = started;
        else started(); // closed while starting
      } catch (error) {
        console.error("event stream", error);
        close();
      }
    },
    cancel: () => close(),
  });

  return new Response(body, {
    headers: {
      "content-type": "text/event-stream",
      "cache-control": "no-cache, no-transform", // no-transform: compressing would hold events back
      "x-accel-buffering": "no",
    },
  });
}

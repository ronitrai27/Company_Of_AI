// The chat answer you are waiting for, live.
import { useCallback, useState } from "react";
import { Live } from "./types";
import { useStream } from "./useStream";

export function useLive() {
  const [live, setLive] = useState<Live>(null);
  useStream(
    "/api/activity/live",
    "live",
    useCallback((data) => setLive(Live.parse(data)), []),
  );
  return live;
}

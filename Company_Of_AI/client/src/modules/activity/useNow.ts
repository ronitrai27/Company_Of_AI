// The time right now, for counting how long something takes. Stands still when nothing runs.
import { useEffect, useState } from "react";

export function useNow(running: boolean, every = 500) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!running) return;
    setNow(Date.now());
    const clock = setInterval(() => setNow(Date.now()), every);
    return () => clearInterval(clock);
  }, [running, every]);
  return now;
}

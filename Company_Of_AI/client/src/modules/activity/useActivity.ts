// One agent's work, live. The browser connects again by itself after a lost connection.
import { useCallback, useEffect, useState } from "react";
import type { AgentId } from "@/modules/office/agents";
import {
  EMPTY,
  fromSnapshot,
  type Story,
  withRun,
  withStep,
  withWords,
} from "./story";
import { AtWork, Run, type Session, Snapshot, Step, Words } from "./types";

type Activity = {
  /** false until the first snapshot is here */
  ready: boolean;
  online: boolean;
  story: Story;
  sessions: Session[];
  atWork: string[];
};

const NOTHING: Activity = {
  ready: false,
  online: true,
  story: EMPTY,
  sessions: [],
  atWork: [],
};

export function useActivity(agent: AgentId, session: string | null) {
  const [activity, setActivity] = useState(NOTHING);
  const [again, setAgain] = useState(0);

  // biome-ignore lint/correctness/useExhaustiveDependencies: `again` asks for a new snapshot
  useEffect(() => {
    const query = new URLSearchParams({ agent, ...(session && { session }) });
    const events = new EventSource(`/api/activity?${query}`);
    let retry: ReturnType<typeof setTimeout> | undefined;
    const change = (part: (now: Activity) => Partial<Activity>) =>
      setActivity((now) => ({ ...now, ...part(now) }));
    const hear = (name: string, use: (data: unknown) => void) =>
      events.addEventListener(name, (e) => use(JSON.parse(e.data)));

    // Never the last agent's work under this agent's name
    change(({ atWork }) => ({ ...NOTHING, atWork }));
    hear("snapshot", (data) => {
      const found = Snapshot.parse(data);
      const { sessions, agents } = found;
      const story = fromSnapshot(found);
      setActivity({
        ready: true,
        online: true,
        story,
        sessions,
        atWork: agents,
      });
    });
    hear("run", (data) =>
      change(({ story }) => ({ story: withRun(story, Run.parse(data)) })),
    );
    hear("step", (data) =>
      change(({ story }) => ({ story: withStep(story, Step.parse(data)) })),
    );
    hear("words", (data) =>
      change(({ story }) => ({ story: withWords(story, Words.parse(data)) })),
    );
    hear("agents", (data) => change(() => ({ atWork: AtWork.parse(data) })));
    events.onerror = () => {
      change(() => ({ online: false }));
      // after an error page the browser gives up, so we ask again ourselves
      if (events.readyState === EventSource.CLOSED)
        retry = setTimeout(() => setAgain((n) => n + 1), 3000);
    };
    return () => {
      clearTimeout(retry);
      events.close();
    };
  }, [agent, session, again]);

  const reload = useCallback(() => setAgain((n) => n + 1), []);
  return { ...activity, reload };
}

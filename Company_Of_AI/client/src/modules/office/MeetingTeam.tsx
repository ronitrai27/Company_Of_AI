"use client";

// The agents in the meeting room, there only during a meeting. Frames are drawn while they walk; once everyone
// sits, nothing is drawn any more.
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import type { Mesh } from "three";
import { Agent } from "./Agent";
import type { AgentId, AgentLook } from "./agents";
import { doorAt, lengthOf, poseAt, queue } from "./meeting";

const SLIDE = 1.12; // metres the door goes into the wall
const SIZE = 0.95; // they fit on the chairs

const calm = () =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function MeetingTeam({
  team,
  leaving,
  door,
  onDone,
  onGreet,
}: {
  team: AgentLook[];
  leaving: boolean;
  /** the glass of the sliding door */
  door: Mesh | undefined;
  /** everyone sits, or everyone is gone */
  onDone: () => void;
  onGreet: (id: AgentId) => boolean;
}) {
  const invalidate = useThree((s) => s.invalidate);
  const going = leaving ? "out" : "in";
  const line = useMemo(
    () =>
      queue(
        team.map((a) => a.id),
        going,
      ),
    [team, going],
  );
  const clock = useRef({ going, t: 0, last: 0, done: false });

  // leaving the room in the middle of it must not leave the door open
  useEffect(
    () => () => {
      if (door) door.position.x = 0;
    },
    [door],
  );

  // biome-ignore lint/correctness/useExhaustiveDependencies: a new direction needs a first frame
  useEffect(() => invalidate(), [going, invalidate]);

  // before the agents, which read the clock
  useFrame(() => {
    const c = clock.current;
    const now = performance.now();
    if (c.going !== going) Object.assign(c, { going, t: 0, done: false });
    if (c.done) return;
    // a slow moment in the browser must not make anyone jump
    c.t += Math.min(0.1, (now - c.last) / 1000);
    c.last = now;
    const length = lengthOf(line, going);
    if (calm()) c.t = length;
    if (door) door.position.x = -SLIDE * doorAt(c.t, line, going);
    if (c.t >= length) {
      c.done = true;
      onDone();
    }
    invalidate();
  }, -1);

  return team.map((look) => (
    <Agent
      key={look.id}
      look={look}
      size={SIZE}
      called={0}
      onGreet={() => onGreet(look.id)}
      pose={() =>
        poseAt(look.id, line.indexOf(look.id), clock.current.t, going)
      }
    />
  ));
}

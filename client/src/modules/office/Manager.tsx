"use client";

// The Manager walks to the whiteboard and back: to write a card that came in while you look at the office, or to read it
// when you ask about the tasks on a call (he answers once he is back). And to the Vault, when he attaches a file of it to an
// email: he takes it out and carries it back. Frames are drawn only until he is home again.
import { useFrame } from "@react-three/fiber";
import { useEffect, useRef, useState } from "react";
import { useTaken } from "@/modules/activity/useLive";
import { useBoard } from "@/modules/board/store";
import { useOfficeDialog } from "@/modules/vault/store";
import { looked } from "@/modules/voice/call";
import { useVoice } from "@/modules/voice/store";
import { Agent, calm, facing } from "./Agent";
import type { AgentLook } from "./agents";
import { boardPose, type Errand, lengthOf, WRITTEN } from "./boardWalk";
import type { Pose } from "./meeting";
import { FETCH_ARRIVED, FETCH_LENGTH, fetchPose } from "./vaultWalk";

export function Manager({
  look,
  called,
  waved,
  onGreet,
}: {
  look: AgentLook;
  called: number;
  waved: number;
  onGreet: () => boolean;
}) {
  const { unwritten, written } = useBoard();
  const asked = useVoice((s) => s.call?.agent === look.id && s.call.looking);
  const hasEmail = useTaken((s) => s.agent === look.id);
  const [away, setAway] = useState<Errand | "fetch" | null>(null);
  const clock = useRef({ t: 0, last: 0 });
  const pose = useRef<Pose | null>(null);

  useEffect(() => {
    const errand = asked ? "read" : unwritten.length ? "write" : null;
    if (away) return;
    if (!errand) {
      if (!hasEmail) return;
      useTaken.setState({ agent: null });
      if (calm()) return;
      clock.current = { t: 0, last: performance.now() };
      pose.current = fetchPose(0, 0);
      return setAway("fetch");
    }
    // no walking for who asked for less motion, and a page in the background draws nothing
    if (calm() || (asked && document.hidden))
      return asked ? looked() : written();
    clock.current = { t: 0, last: performance.now() };
    pose.current = boardPose(0, 0, errand);
    setAway(errand);
  }, [away, asked, unwritten, written, hasEmail]);

  // leaving the office on his way there: the card must not stay away from the wall
  useEffect(() => () => written(), [written]);

  // the call has to know if somebody can walk at all
  useEffect(() => {
    useVoice.setState({ walks: true });
    return () => {
      useVoice.setState({ walks: false });
      looked();
    };
  }, []);

  // before the agent, which reads the pose
  useFrame(({ camera, invalidate }) => {
    if (!away) return;
    const c = clock.current;
    const now = performance.now();
    // a slow moment in the browser must not make him jump
    const before = c.t;
    c.t += Math.min(0.1, (now - c.last) / 1000);
    c.last = now;
    if (away === "fetch") {
      pose.current = fetchPose(c.t, facing(camera));
      if (before < FETCH_ARRIVED && c.t >= FETCH_ARRIVED)
        useOfficeDialog.getState().noteSave(); // opens the doors once
      if (c.t >= FETCH_LENGTH) setAway(null);
      return invalidate();
    }
    pose.current = boardPose(c.t, facing(camera), away);
    const home = c.t >= lengthOf(away);
    if (away === "write" && c.t >= WRITTEN && !home) written();
    if (home) {
      if (away === "read") looked();
      setAway(null);
    }
    invalidate();
  }, -1);

  return (
    <Agent
      look={look}
      called={called}
      waved={waved}
      onGreet={onGreet}
      pose={away ? () => pose.current : undefined}
    />
  );
}

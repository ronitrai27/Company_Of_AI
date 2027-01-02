"use client";

// Everything in the office that the user can change (decor.ts). Click one to open its dialog.
import { Line, useGLTF } from "@react-three/drei";
import {
  Component,
  type ReactNode,
  Suspense,
  useDeferredValue,
  useEffect,
  useState,
} from "react";
import { DecorModel } from "./DecorModel";
import {
  coverOf,
  itemIn,
  modelOf,
  SLOTS,
  type Slot,
  type SlotId,
  SURFACES,
} from "./decor";
import { Label } from "./Label";
import { useLook } from "./look";

export function OfficeDecor({
  picked,
  onPick,
}: {
  /** the one that is being changed */
  picked: SlotId | "style" | null;
  onPick: (slot: SlotId) => void;
}) {
  // deferred: what stands there now stays until the new one has loaded, and a whole look changes at once
  const placed = useDeferredValue(useLook((s) => s.placed));
  const [hot, setHot] = useState<SlotId | null>(null);
  const [ready, setReady] = useState(false); // from now on, a new item was chosen by the user
  useEffect(() => setReady(true), []);

  useEffect(() => {
    if (!hot) return;
    document.body.style.cursor = "pointer";
    return () => {
      document.body.style.cursor = "";
    };
  }, [hot]);

  return (
    <>
      <SkipBroken>
        <WaitForAll />
      </SkipBroken>
      {SLOTS.map((slot) => {
        const item = itemIn(slot, placed);
        const isPicked = picked === slot.id;
        return (
          <group key={slot.id}>
            <Suspense fallback={null}>
              {item && (
                <SkipBroken key={item}>
                  <DecorModel
                    slot={slot}
                    item={item}
                    pop={ready}
                    lit={hot === slot.id}
                    onHover={(on) =>
                      setHot((h) => (on ? slot.id : h === slot.id ? null : h))
                    }
                    onClick={() => onPick(slot.id)}
                  />
                </SkipBroken>
              )}
            </Suspense>
            {isPicked && !item && <EmptyPlace slot={slot} />}
            {/* the vault has its name like the boards; while something is being changed, only that has one */}
            {(isPicked || (!picked && slot.id === "vault")) && (
              <Label
                at={slot.label}
                text={slot.name}
                dot={slot.id === "vault" ? "#2e9d5b" : "#171717"}
                hot={isPicked || hot === slot.id}
              />
            )}
          </group>
        );
      })}
    </>
  );
}

/** Keeps the loading logo until every item is here, so the office never shows up half empty. */
function WaitForAll() {
  const [first] = useState(() => {
    const { placed } = useLook.getState();
    const items = SLOTS.flatMap((slot) => {
      const item = itemIn(slot, placed);
      return item ? [modelOf(slot.id, item)] : [];
    });
    const covers = SURFACES.flatMap(({ id }) => {
      const item = coverOf(id, placed);
      return item === "original" ? [] : [modelOf(id, item)];
    });
    return [...items, ...covers];
  });
  useGLTF(first);
  return null;
}

/** Shows where on the wall a painting would hang. */
function EmptyPlace({ slot }: { slot: Slot }) {
  const [w, h] = [0.55, 0.4];
  return (
    <group
      position={slot.at}
      rotation={[0, slot.leftWall ? Math.PI / 2 : 0, 0]}
    >
      <Line
        points={[
          [-w, -h, 0.02],
          [w, -h, 0.02],
          [w, h, 0.02],
          [-w, h, 0.02],
          [-w, -h, 0.02],
        ]}
        color="#8a8a8a"
        lineWidth={1.5}
        dashed
        dashSize={0.08}
        gapSize={0.06}
        toneMapped={false}
      />
    </group>
  );
}

/** One model that does not load must not take the whole office with it: that place just stays empty. */
export class SkipBroken extends Component<
  { children: ReactNode },
  { broken: boolean }
> {
  state = { broken: false };
  static getDerivedStateFromError() {
    return { broken: true };
  }
  render() {
    return this.state.broken ? null : this.props.children;
  }
}

// Up to three logos of connected apps, picked at random, at the end of the sidebar's Connections line.
import Image from "next/image";
import { useMemo } from "react";
import { APPS, logoOf } from "./apps";
import { useConnections } from "./store";

const MOST = 3;

export function ConnectedLogos() {
  // As one text, so the picks only change when the connected apps do
  const connected = useConnections((s) =>
    (s.connections ?? [])
      .filter((c) => c.state === "connected")
      .map((c) => c.slug)
      .sort()
      .join(),
  );
  const picks = useMemo(() => {
    const slugs = connected.split(",");
    return APPS.filter((app) => slugs.includes(app.slug))
      .map((app) => ({ app, order: Math.random() }))
      .sort((a, b) => a.order - b.order)
      .slice(0, MOST);
  }, [connected]);

  return (
    <span className="ml-auto flex gap-1.5 rail:hidden" aria-hidden="true">
      {picks.map(({ app }) => (
        <Image
          key={app.slug}
          src={logoOf(app)}
          alt=""
          width={18}
          height={18}
          unoptimized
          className="size-4.5 object-contain"
        />
      ))}
    </span>
  );
}

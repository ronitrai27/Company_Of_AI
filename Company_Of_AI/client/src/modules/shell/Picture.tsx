"use client";

// A picture with a spinner until it is there. Every picture in public/ is a small WebP already, so nothing is made
// smaller on the way (next.config.ts). The element around it must be `relative`: the spinner sits in its middle.
import { Loader2 } from "lucide-react";
import Image from "next/image";
import { useState } from "react";

const TRIES = 3;

type Size = { fill: true } | { width: number; height: number };

export function Picture({
  src,
  className,
  preload,
  ...size
}: { src: string; className?: string; preload?: boolean } & Size) {
  const [loaded, setLoaded] = useState("");
  const [failed, setFailed] = useState(0);
  const loading = loaded !== src && failed < TRIES;

  return (
    <>
      <Image
        {...size}
        src={failed > 0 && failed < TRIES ? `${src}?again=${failed}` : src}
        alt=""
        preload={preload}
        onLoad={() => setLoaded(src)}
        onError={() => setFailed((n) => Math.min(n + 1, TRIES))}
        className={className}
      />
      {loading && (
        // it waits a moment, so a picture that is there at once shows no spinner
        <span className="pointer-events-none absolute inset-0 grid place-items-center opacity-100 transition-opacity delay-150 starting:opacity-0">
          <Loader2
            className="size-5 max-h-1/2 animate-spin text-neutral-600 motion-reduce:animate-none"
            aria-hidden="true"
          />
        </span>
      )}
    </>
  );
}

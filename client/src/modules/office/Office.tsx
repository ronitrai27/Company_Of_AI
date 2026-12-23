"use client";

// Loads the 3D scene only in the browser (three.js needs WebGL), and keeps it out of the server bundle.
// The logo covers it from the first moment until the room is really on screen.
import dynamic from "next/dynamic";
import { useState } from "react";
import { AikyaMark } from "@/modules/brand/AikyaMark";

const OfficeCanvas = dynamic(() => import("./OfficeCanvas"), { ssr: false });

export default function Office() {
  const [ready, setReady] = useState(false);

  return (
    <div
      className="absolute inset-0 isolate overflow-hidden"
      aria-busy={!ready}
    >
      <OfficeCanvas onReady={setReady} />
      <output
        className={`absolute inset-0 z-20 grid place-items-center bg-white transition-[opacity,visibility] duration-500 ${ready ? "invisible opacity-0" : ""}`}
      >
        {!ready && <span className="sr-only">Loading your office</span>}
        <div className={ready ? "" : "aikya-loading"}>
          <AikyaMark className="size-20 overflow-visible" />
        </div>
      </output>
    </div>
  );
}

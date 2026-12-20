"use client";

// Loads the 3D scene only in the browser (three.js needs WebGL), and keeps it out of the server bundle.
import dynamic from "next/dynamic";

const OfficeCanvas = dynamic(() => import("./OfficeCanvas"), {
  ssr: false,
  loading: () => (
    <div className="grid h-full place-items-center text-sm text-zinc-400">
      Loading office…
    </div>
  ),
});

export default function Office() {
  return <OfficeCanvas />;
}

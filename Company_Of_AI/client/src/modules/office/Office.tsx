"use client";

// Loads the 3D scene only in the browser (three.js needs WebGL), and keeps it out of the server bundle.
// The logo covers it from the first moment until the room is really on screen.
import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import { AikyaMark } from "@/modules/brand/AikyaMark";
import { WelcomeDialog } from "@/modules/company/WelcomeDialog";
import { COMPANY_INFO } from "@/modules/vault/files";
import { useOfficeDialog } from "@/modules/vault/store";
import { VaultDialog } from "@/modules/vault/VaultDialog";

const OfficeCanvas = dynamic(() => import("./OfficeCanvas"), { ssr: false });

export default function Office({
  user,
  askAboutCompany,
}: {
  user: string;
  /** there is no company-info.md yet */
  askAboutCompany: boolean;
}) {
  const [ready, setReady] = useState(false);
  const { open, show, openVault } = useOfficeDialog();

  // Asked once per visit: "Skip for now" is remembered until the tab is closed
  const key = `asked-about-company-${user}`;
  useEffect(() => {
    if (!ready || !askAboutCompany || sessionStorage.getItem(key)) return;
    show({ is: "welcome" });
  }, [ready, askAboutCompany, key, show]);
  useEffect(() => () => show(null), [show]); // leaving the page closes it

  const dontAskAgain = () => sessionStorage.setItem(key, "yes");

  // Not `isolate`: the decor dialog and the agent's sheet in here must be able to lie over the header (z-12)
  return (
    <div className="absolute inset-0 overflow-hidden" aria-busy={!ready}>
      <OfficeCanvas onReady={setReady} />
      <output
        className={`absolute inset-0 z-11 grid place-items-center bg-white transition-[opacity,visibility] duration-500 ${ready ? "invisible opacity-0" : ""}`}
      >
        {!ready && <span className="sr-only">Loading your office</span>}
        <div className={ready ? "" : "aikya-loading"}>
          <AikyaMark className="size-20 overflow-visible" />
        </div>
      </output>
      {open?.is === "welcome" && (
        <WelcomeDialog
          onSkip={() => {
            dontAskAgain();
            show(null);
          }}
          onDone={dontAskAgain}
          onOpenVault={() => openVault(COMPANY_INFO)}
        />
      )}
      {open?.is === "vault" && (
        <VaultDialog start={open.file} onClose={() => show(null)} />
      )}
    </div>
  );
}

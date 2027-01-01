import { Monitor } from "lucide-react";
import { AikyaLogo } from "@/modules/brand/AikyaMark";

/** The app is made for computers. Phones, tablets and narrow windows see this instead (the layout decides). */
export default function ScreenTooSmall() {
  return (
    <div className="flex h-dvh flex-col items-center justify-center gap-4 bg-white p-8 text-center font-sans min-[1200px]:hidden">
      <AikyaLogo className="mb-4 text-xl text-neutral-900" />
      <Monitor className="size-8 text-neutral-600" aria-hidden="true" />
      <h1 className="text-lg font-semibold text-neutral-900">
        Open Aikya on a bigger screen
      </h1>
      <p className="max-w-sm text-sm text-balance text-neutral-600">
        Your office needs a window at least 1200 pixels wide. We recommend 1440
        × 900 or more. Already on a computer? Make the window wider or zoom out.
      </p>
    </div>
  );
}

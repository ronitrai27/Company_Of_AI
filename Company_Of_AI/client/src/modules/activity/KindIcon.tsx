// The icon of a step, or the logo of the app it used. Its name shows on hover and is read aloud.
import Image from "next/image";
import type { StepKind } from "./stepKinds";

export function KindIcon({
  kind,
  failed = false,
}: {
  kind: StepKind;
  failed?: boolean;
}) {
  return (
    <span
      title={kind.name}
      className={`grid size-6 shrink-0 place-items-center ${failed ? "text-red-700" : "text-neutral-600"}`}
    >
      {kind.logo ? (
        <Image src={kind.logo} alt="" width={16} height={16} unoptimized />
      ) : (
        "Icon" in kind && <kind.Icon className="size-4" aria-hidden="true" />
      )}
      <span className="sr-only">{kind.name}</span>
    </span>
  );
}

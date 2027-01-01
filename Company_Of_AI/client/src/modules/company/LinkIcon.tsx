import { Globe } from "lucide-react";
import { linkKind } from "./intro";

/** The GitHub or GitLab logo, or a globe for any other website. */
export function LinkIcon({ link }: { link: string }) {
  const kind = linkKind(link);
  if (kind === "website")
    return <Globe className="size-4.5" aria-hidden="true" />;
  return (
    <svg viewBox="0 0 24 24" className="size-4.5" aria-hidden="true">
      {kind === "github" ? (
        <path
          fill="#171717"
          d="M12 .5a11.5 11.5 0 0 0-3.64 22.41c.58.1.79-.25.79-.56v-2c-3.2.7-3.88-1.36-3.88-1.36-.52-1.33-1.28-1.69-1.28-1.69-1.05-.71.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.77 2.7 1.26 3.36.96.1-.75.4-1.26.73-1.55-2.55-.29-5.24-1.28-5.24-5.68 0-1.26.45-2.28 1.19-3.09-.12-.29-.52-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11 11 0 0 1 5.77 0c2.2-1.49 3.16-1.18 3.16-1.18.63 1.59.23 2.76.11 3.05.74.81 1.19 1.83 1.19 3.09 0 4.41-2.69 5.38-5.26 5.67.42.36.78 1.06.78 2.14v3.02c0 .31.21.67.8.56A11.5 11.5 0 0 0 12 .5Z"
        />
      ) : (
        <>
          <path fill="#e24329" d="m12 22.5 4.2-12.9H7.8L12 22.5Z" />
          <path
            fill="#fc6d26"
            d="M12 22.5 7.8 9.6H2L12 22.5Zm0 0 4.2-12.9H22L12 22.5Z"
          />
          <path
            fill="#fca326"
            d="m2 9.6-1.3 3.9c-.1.4 0 .8.4 1L12 22.5 2 9.6Zm20 0 1.3 3.9c.1.4 0 .8-.4 1L12 22.5 22 9.6Z"
          />
          <path
            fill="#e24329"
            d="M2 9.6h5.8L5.3 2c-.1-.4-.7-.4-.8 0L2 9.6Zm20 0h-5.8L18.7 2c.1-.4.7-.4.8 0L22 9.6Z"
          />
        </>
      )}
    </svg>
  );
}

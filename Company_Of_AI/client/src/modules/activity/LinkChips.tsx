// The pages a step read, as small chips with each site's icon. The first few, and the rest on a click.
import { Globe } from "lucide-react";
import Image from "next/image";
import { useState } from "react";
import { hostOf } from "./story";
import type { Step } from "./types";

const FIRST = 4;

export function LinkChips({ links }: { links: Step["links"] }) {
  const [all, setAll] = useState(false);
  // Addresses come from websites. Only a normal web address may be clicked.
  const web = links.filter((link) => hostOf(link.url));
  if (!web.length) return null;
  const more = all ? 0 : Math.max(0, web.length - FIRST);

  return (
    <ul className="mt-0.5 mb-1 ml-8.5 flex flex-wrap gap-1.5">
      {web.slice(0, web.length - more).map(({ title, url }) => (
        <li key={url} className="max-w-full min-w-0">
          <a
            href={url}
            target="_blank"
            rel="noopener noreferrer"
            title={url}
            className="flex h-7 items-center gap-1.5 rounded-md bg-neutral-100 px-2 text-xs text-neutral-900 outline-none transition-colors hover:bg-neutral-200 focus-visible:ring-2 focus-visible:ring-neutral-900"
          >
            <SiteIcon host={hostOf(url)} />
            <span className="truncate">{title || hostOf(url)}</span>
          </a>
        </li>
      ))}
      {more > 0 && (
        <li>
          <button
            type="button"
            onClick={() => setAll(true)}
            className="h-7 cursor-pointer rounded-md px-1.5 text-xs font-medium text-neutral-900 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-neutral-900"
          >
            {more}+ more
          </button>
        </li>
      )}
    </ul>
  );
}

/** From DuckDuckGo's icon service, so the browser never visits the page itself. It learns the site's name only. */
function SiteIcon({ host }: { host: string }) {
  const [missing, setMissing] = useState(false);
  if (missing)
    return (
      <Globe
        className="size-3.5 shrink-0 text-neutral-600"
        aria-hidden="true"
      />
    );
  return (
    <Image
      src={`https://icons.duckduckgo.com/ip3/${encodeURIComponent(host)}.ico`}
      alt=""
      width={14}
      height={14}
      unoptimized
      referrerPolicy="no-referrer"
      onError={() => setMissing(true)}
      className="size-3.5 shrink-0 rounded-sm"
    />
  );
}

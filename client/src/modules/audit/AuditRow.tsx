// One entry: who did what and when, on a line that runs down the day. A click opens the details.
import {
  ChevronDown,
  CircleQuestionMark,
  MessageCircle,
  ShieldAlert,
  ShieldX,
} from "lucide-react";
import Image from "next/image";
import { useState } from "react";
import { useActivityPanel } from "@/modules/activity/store";
import { AGENTS } from "@/modules/office/agents";
import Avatar from "@/modules/shell/Avatar";
import { type Entry, storyOf } from "./entry";
import { exactTime, shortTime } from "./times";

const ring = "outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

export function AuditRow({
  entry,
  user,
  now,
  last,
}: {
  entry: Entry;
  user: { id: string; image?: string | null };
  now: number;
  /** of its day: the line ends here */
  last: boolean;
}) {
  const [open, setOpen] = useState(false);
  const openChat = useActivityPanel((s) => s.openChat);
  const { did, what, more, badge, lines } = storyOf(entry);
  const agent = AGENTS.find((a) => a.id === entry.slug);
  const Badge = badge === "Refused" ? ShieldX : ShieldAlert;

  return (
    <li className="relative">
      {!last && (
        <span
          aria-hidden="true"
          className="absolute top-11 -bottom-2 left-[17px] w-px bg-neutral-300"
        />
      )}
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className={`group flex w-full cursor-pointer items-start gap-3 rounded-md py-2 pr-2 text-left ${ring}`}
      >
        <span className="grid size-9 shrink-0 place-items-center">
          {entry.by === "you" ? (
            <Avatar {...user} className="size-8 rounded-full" />
          ) : agent ? (
            <Image
              src={`/agents/${agent.id}.webp`}
              alt=""
              width={64}
              height={64}
              unoptimized
              className="size-8 rounded-full object-contain"
              style={{ backgroundColor: `${agent.color}38` }}
            />
          ) : (
            <span className="grid size-8 place-items-center rounded-full bg-neutral-100 text-neutral-600">
              <CircleQuestionMark className="size-4" aria-hidden="true" />
            </span>
          )}
        </span>
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-2 text-sm text-neutral-600">
            <span className="truncate">
              <b className="font-medium text-neutral-900">
                {entry.by === "you" ? "You" : entry.name}
              </b>{" "}
              {did} <b className="font-medium text-neutral-900">{what}</b>
            </span>
            {badge && (
              <span
                className={`flex shrink-0 items-center gap-1 rounded-full border px-2 py-px text-xs font-medium ${
                  badge === "Refused"
                    ? "border-red-300 bg-red-50 text-red-700"
                    : "border-orange-300 bg-orange-50 text-orange-700"
                }`}
              >
                <Badge className="size-3" aria-hidden="true" />
                {badge}
              </span>
            )}
          </span>
          {more && (
            <span className="mt-0.5 block truncate text-[13px] text-neutral-600">
              {more}
            </span>
          )}
        </span>
        <time
          dateTime={new Date(entry.at).toISOString()}
          title={exactTime(entry.at)}
          className="shrink-0 pt-0.5 text-[13px] text-neutral-600 tabular-nums"
        >
          {shortTime(entry.at, now)}
        </time>
        <ChevronDown
          aria-hidden="true"
          className={`mt-1 size-4 shrink-0 text-neutral-600 transition-transform motion-reduce:transition-none ${open ? "rotate-180" : ""}`}
        />
      </button>

      {open && (
        <div className="mb-3 ml-12 rounded-md border border-neutral-300 bg-neutral-50 px-4 py-3">
          <dl className="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-6 gap-y-1.5 text-[13px]">
            <Line name="Time" text={exactTime(entry.at)} />
            {badge === "Refused" && <Line name="Reason" text={more} />}
            {lines.map(([name, text]) => (
              <Line key={name} name={name} text={text} />
            ))}
            <Line name="Entry" text={`${entry.seq}`} />
          </dl>
          {agent && entry.run?.title && (
            <button
              type="button"
              onClick={() => openChat(agent.id, entry.run?.session)}
              className={`mt-3 flex h-8 cursor-pointer items-center gap-1.5 rounded-md border border-neutral-300 bg-white px-2.5 text-[13px] font-medium text-neutral-900 transition-colors hover:bg-neutral-100 ${ring}`}
            >
              <MessageCircle className="size-4" aria-hidden="true" />
              {entry.run.session ? "Open the chat" : "Open the work"}
            </button>
          )}
        </div>
      )}
    </li>
  );
}

const Line = ({ name, text }: { name: string; text: string }) => (
  <>
    <dt className="text-neutral-600">{name}</dt>
    <dd className="break-words text-neutral-900">
      {name === "Link" && text.startsWith("https://") ? (
        <a
          href={text}
          target="_blank"
          rel="noreferrer"
          className="underline underline-offset-2"
        >
          {text}
        </a>
      ) : (
        text
      )}
    </dd>
  </>
);

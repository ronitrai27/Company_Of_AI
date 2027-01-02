"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useActivityPanel } from "@/modules/activity/store";
import { useConnections } from "@/modules/connections/store";
import { ActivityIcon, ConnectionsIcon, StyleIcon } from "./icons";
import { NAV } from "./nav";
import { useFullView, useStyleButton } from "./store";

const button =
  "pointer-events-auto grid size-9 cursor-pointer place-items-center rounded-xl border border-neutral-300 bg-white outline-none transition-colors hover:bg-neutral-100 focus-visible:ring-2 focus-visible:ring-neutral-900 aria-expanded:bg-neutral-100";

/** Breadcrumbs made from the address: /home/tasks -> Aikya > Home > Tasks. On the right: change the style of the office, connect your apps, and see what the agents do.
 *  In full view only the buttons on the right stay. */
export default function Header() {
  const full = useFullView((s) => s.full);
  const openConnections = useConnections((s) => s.setOpen);
  const activity = useActivityPanel();
  const askStyle = useStyleButton((s) => s.ask);
  const path = usePathname();
  const parts = path.split("/").filter(Boolean);
  const crumbs = parts.map((part, i) => {
    const href = `/${parts.slice(0, i + 1).join("/")}`;
    const name = part[0].toUpperCase() + part.slice(1).replaceAll("-", " ");
    return { href, label: NAV.find((n) => n.href === href)?.label ?? name };
  });

  // z-12: over the office and its loading cover (z-11), under every panel and dialog (z-15 and up)
  return (
    <header className="pointer-events-none absolute inset-x-0 top-0 z-12 flex h-14 items-center justify-between px-5">
      <nav
        aria-label="Breadcrumb"
        className={full ? "invisible" : "pointer-events-auto"}
      >
        <ol className="flex items-center gap-1.5 text-sm">
          <li className="text-neutral-600">Aikya</li>
          {crumbs.map(({ href, label }, i) => (
            <li key={href} className="flex items-center gap-1.5">
              <ChevronRight
                className="size-3.5 text-neutral-600"
                aria-hidden="true"
              />
              {i === crumbs.length - 1 ? (
                <span
                  aria-current="page"
                  className="font-medium text-neutral-900"
                >
                  {label}
                </span>
              ) : (
                <Link
                  href={href}
                  className="text-neutral-600 hover:text-neutral-900"
                >
                  {label}
                </Link>
              )}
            </li>
          ))}
        </ol>
      </nav>
      <div className="flex gap-2">
        {path === "/home" && (
          <button
            type="button"
            aria-label="Change style"
            title="Change style"
            aria-haspopup="dialog"
            onClick={askStyle}
            className={button}
          >
            <StyleIcon className="size-6" />
          </button>
        )}
        <button
          type="button"
          aria-label="Connections"
          title="Connections"
          aria-haspopup="dialog"
          onClick={() => openConnections(true)}
          className={button}
        >
          <ConnectionsIcon className="size-6" />
        </button>
        <button
          type="button"
          aria-label="Activity"
          title="Activity"
          aria-expanded={activity.open}
          aria-controls="activity"
          onClick={activity.toggle}
          className={button}
        >
          <ActivityIcon className="size-6" />
        </button>
      </div>
    </header>
  );
}

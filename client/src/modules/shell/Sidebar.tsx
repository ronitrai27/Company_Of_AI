"use client";

import { PanelLeft, Search } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { AikyaLogo } from "@/modules/brand/AikyaMark";
import { NAV } from "./nav";
import { useFullView } from "./store";
import UserCard, { type ShellUser } from "./UserCard";

// The layout reads this cookie, so the sidebar already has the right width when the page arrives
const COOKIE = "sidebar";

const focusRing =
  "outline-none focus-visible:ring-2 focus-visible:ring-neutral-900";

/** Wide or a narrow rail of icons. `rail:` (globals.css) styles the narrow one. */
export default function Sidebar({
  user,
  startOpen,
}: {
  user: ShellUser;
  startOpen: boolean;
}) {
  const pathname = usePathname();
  const [wide, setWide] = useState(startOpen);
  const [search, setSearch] = useState("");
  const { full, setFull } = useFullView();
  const open = wide && !full; // full view closes the sidebar, and leaving it brings it back

  const links = NAV.filter(({ label }) =>
    label.toLowerCase().includes(search.trim().toLowerCase()),
  );

  function toggle() {
    setFull(false);
    setWide(!open);
    // biome-ignore lint/suspicious/noDocumentCookie: the simple way works in every browser
    document.cookie = `${COOKIE}=${open ? "closed" : "open"}; path=/; max-age=31536000; samesite=lax`;
  }

  return (
    <div
      data-open={open}
      className="relative z-30 w-64 shrink-0 transition-[width] duration-200 ease-out motion-reduce:transition-none rail:w-16"
    >
      <aside className="absolute inset-y-0 left-0 flex w-64 flex-col overflow-hidden border-r border-neutral-300 bg-neutral-50 transition-[width] duration-200 ease-out motion-reduce:transition-none rail:w-16">
        <div className="flex h-14 shrink-0 items-center justify-between px-3 rail:h-24 rail:flex-col rail:justify-center rail:gap-2">
          <Link
            href="/home"
            aria-label="Aikya home"
            className={`flex h-9 items-center overflow-hidden rounded-lg px-1.5 rail:w-9 ${focusRing}`}
          >
            <AikyaLogo className="shrink-0 text-[15px] text-neutral-900 rail:-ml-0.5" />
          </Link>
          <button
            type="button"
            onClick={toggle}
            aria-label="Toggle sidebar"
            title="Toggle sidebar"
            className={`grid size-9 shrink-0 cursor-pointer place-items-center rounded-lg text-neutral-500 transition-colors hover:bg-neutral-200/70 hover:text-neutral-900 ${focusRing}`}
          >
            <PanelLeft className="size-[18px]" aria-hidden="true" />
          </button>
        </div>

        <p className="pb-3 text-center text-[13px] whitespace-nowrap text-neutral-500 rail:hidden">
          Your company, always on
        </p>
        <div className="shrink-0 border-b border-neutral-300 px-3 pb-3">
          {/* on the rail only the icon shows, and clicking it opens the sidebar */}
          <label
            title="Search"
            className="flex h-9 cursor-text items-center gap-2 rounded-lg border border-neutral-300 bg-white px-[10px] text-neutral-500 focus-within:border-neutral-900 rail:cursor-pointer"
          >
            <Search className="size-4 shrink-0" aria-hidden="true" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onFocus={() => !open && toggle()}
              placeholder="Search"
              aria-label="Search"
              className="w-full min-w-0 bg-transparent text-sm text-neutral-900 outline-none placeholder:text-neutral-500 rail:opacity-0"
            />
          </label>
        </div>

        <nav aria-label="Main" className="flex-1 overflow-y-auto px-3 pt-3">
          <ul className="flex flex-col gap-1">
            {links.map(({ href, label, icon: Icon }) => {
              const active =
                pathname === href || pathname.startsWith(`${href}/`);
              return (
                <li key={href}>
                  <Link
                    href={href}
                    title={label}
                    aria-current={active ? "page" : undefined}
                    className={`flex h-10 items-center gap-3 rounded-lg border px-[10px] text-sm font-medium whitespace-nowrap transition-colors ${focusRing} ${
                      active
                        ? "border-neutral-300 bg-white text-neutral-900"
                        : "border-transparent text-neutral-600 hover:bg-neutral-200/70 hover:text-neutral-900"
                    }`}
                  >
                    <Icon className="size-[18px] shrink-0" aria-hidden="true" />
                    <span className="rail:sr-only">{label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
          {links.length === 0 && (
            <p className="px-[10px] text-sm text-neutral-500 rail:hidden">
              Nothing called "{search.trim()}"
            </p>
          )}
        </nav>

        <div className="shrink-0 p-3">
          <UserCard user={user} />
        </div>
      </aside>
    </div>
  );
}

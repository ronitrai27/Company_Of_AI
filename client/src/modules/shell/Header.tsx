"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { NAV } from "./nav";
import { useFullView } from "./store";

/** Breadcrumbs made from the address: /home/tasks -> Aikya > Home > Tasks. */
export default function Header() {
  const full = useFullView((s) => s.full);
  const parts = usePathname().split("/").filter(Boolean);
  const crumbs = parts.map((part, i) => {
    const href = `/${parts.slice(0, i + 1).join("/")}`;
    const name = part[0].toUpperCase() + part.slice(1).replaceAll("-", " ");
    return { href, label: NAV.find((n) => n.href === href)?.label ?? name };
  });

  if (full) return null;
  return (
    <header className="pointer-events-none absolute inset-x-0 top-0 z-10 flex h-14 items-center px-5">
      <nav aria-label="Breadcrumb" className="pointer-events-auto">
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
    </header>
  );
}

import type { ComponentType } from "react";
import { AuditIcon, HomeIcon, SettingsIcon } from "./icons";

export type NavItem = {
  href: string;
  label: string;
  icon: ComponentType<{ className?: string }>;
};

/** The sidebar links. The breadcrumbs take their names from here too. */
export const NAV: NavItem[] = [
  { href: "/home", label: "Home", icon: HomeIcon },
];

/** Below Connections, which opens a dialog and is no link. */
export const AUDIT: NavItem = {
  href: "/audit-log",
  label: "Audit log",
  icon: AuditIcon,
};

/** Sits at the bottom of the sidebar, above the user. */
export const SETTINGS: NavItem = {
  href: "/settings",
  label: "Settings",
  icon: SettingsIcon,
};

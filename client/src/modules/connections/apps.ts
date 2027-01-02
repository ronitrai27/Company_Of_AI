// The apps a company can connect, and what the dialog knows about each one.
// To add an app: one line here with its Composio slug, and its logo in public/apps/<slug>.svg.

export type App = {
  /** the name Composio uses */
  slug: string;
  name: string;
  /** what agents can use it for */
  about: string;
  /** Set for apps without a login page: they give out a key, which the user types on Composio's page. */
  key?: "API_KEY" | "BEARER_TOKEN";
  /** Set when only specialists use it. The others never see it in their panel. */
  only?: ("Manager" | "Researcher" | "GTM")[];
  /** Roles that don't get it, although others do. */
  without?: "GTM"[];
};

export const APPS: App[] = [
  { slug: "gmail", name: "Gmail", about: "Email" },
  { slug: "slack", name: "Slack", about: "Team chat" },
  { slug: "notion", name: "Notion", about: "Notes and docs" },
  { slug: "googledrive", name: "Google Drive", about: "Files" },
  {
    slug: "googlesheets",
    name: "Google Sheets",
    about: "Spreadsheets",
    only: ["Manager", "GTM"],
  },
  {
    slug: "hubspot",
    name: "HubSpot",
    about: "Contacts and deals",
    only: ["GTM"],
  },
  { slug: "stripe", name: "Stripe", about: "Payments" },
  { slug: "quickbooks", name: "QuickBooks", about: "Accounting" },
  { slug: "linear", name: "Linear", about: "Issues and plans" },
  { slug: "github", name: "GitHub", about: "Code" },
  { slug: "sentry", name: "Sentry", about: "App errors" },
  { slug: "intercom", name: "Intercom", about: "Customer chat" },
  {
    slug: "grafana",
    name: "Grafana",
    about: "Dashboards and alerts",
    key: "BEARER_TOKEN",
  },
  {
    slug: "googlecalendar",
    name: "Google Calendar",
    about: "Meetings",
    only: ["Manager", "GTM"],
  },
  {
    slug: "calendly",
    name: "Calendly",
    about: "Booking links",
    only: ["Manager", "GTM"],
  },
  {
    slug: "apollo",
    name: "Apollo",
    about: "Leads and emails",
    key: "API_KEY",
    only: ["GTM"],
  },
  {
    slug: "hunter",
    name: "Hunter",
    about: "Work emails",
    key: "API_KEY",
    only: ["GTM"],
  },
  {
    slug: "fathom",
    name: "Fathom",
    about: "Meeting notes",
    only: ["Manager", "GTM"],
  },
  { slug: "jira", name: "Jira", about: "Issues and projects" },
  {
    slug: "googledocs",
    name: "Google Docs",
    about: "Documents",
    without: ["GTM"],
  },
  { slug: "confluence", name: "Confluence", about: "Company knowledge" },
  { slug: "zendesk", name: "Zendesk", about: "Support tickets" },
  {
    slug: "posthog",
    name: "PostHog",
    about: "Product analytics",
    key: "API_KEY",
  },
  {
    slug: "google_search_console",
    name: "Search Console",
    about: "Google searches",
    only: ["Researcher"],
  },
  {
    slug: "google_analytics",
    name: "Google Analytics",
    about: "Website visitors",
    only: ["Researcher"],
  },
  {
    slug: "reddit",
    name: "Reddit",
    about: "What people say",
    only: ["Researcher", "GTM"],
  },
  {
    slug: "youtube",
    name: "YouTube",
    about: "Videos and comments",
    only: ["Researcher"],
  },
];

export const logoOf = (app: App) => `/apps/${app.slug}.svg`;

export type Connection = {
  slug: string;
  /** "expired": it worked before, but the app wants a new login */
  state: "connected" | "expired";
  /** whose account it is, if the app tells us */
  account?: string;
};

/** One connected account, as Composio lists it. */
export type Account = {
  status: string;
  toolkit: { slug: string };
  data?: { displayName?: unknown } | null;
};

/** One entry per app. Logins that were started and never finished are left out. */
export function connectionsFrom(accounts: Account[]): Connection[] {
  const found = new Map<string, Connection>();
  for (const { status, toolkit, data } of accounts) {
    const { slug } = toolkit;
    if (status === "ACTIVE") {
      const account = data?.displayName;
      found.set(slug, {
        slug,
        state: "connected",
        ...(typeof account === "string" && account && { account }),
      });
    } else if (
      (status === "EXPIRED" || status === "INACTIVE") &&
      !found.has(slug)
    )
      found.set(slug, { slug, state: "expired" });
  }
  return [...found.values()];
}

/** The page that ends a login says here which app it was (its slug), and the open page looks again. */
export const CHANNEL = "aikya-connections";

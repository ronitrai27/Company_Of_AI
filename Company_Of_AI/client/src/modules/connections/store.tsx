// The company's connected apps, shared by the sidebar and the dialog.
// Connecting opens the app's login in a small window, so the office stays open.
import { useEffect } from "react";
import { create } from "zustand";
import { APPS, type App, CHANNEL, type Connection } from "./apps";
import { hideExpired, showConnected, showExpired } from "./ConnectedToast";

/** An app can take our access away at any time, so we look again now and then while the page is open. */
const LOOK_AGAIN = 5 * 60_000;
/** After a login Composio needs some seconds before it lists the new account. Until then we ask every second. */
const ASK_AGAIN = 1000;
const LOGIN_DONE = 40_000; // how long, when the login has ended
const CAME_BACK = 10_000; // and when we only know that the user is back on our page: maybe they closed the login
/** Expired apps the founder was told about. Told again only after it worked in between. */
const told = new Set<string>();

const WINDOW = "popup,width=560,height=760";

type Connections = {
  /** Whether the dialog is open. Any button in the app can open it. */
  open: boolean;
  setOpen: (open: boolean) => void;
  /** undefined until we know */
  connections?: Connection[];
  /** the slug of the app we are working on */
  busy?: string;
  /** Slugs of apps with a login on its way. Until it ends, "expired" is old news and is not shown. */
  connecting: string[];
  problem: string;
  load: () => Promise<void>;
  connect: (app: App) => Promise<void>;
  disconnect: (app: App) => Promise<void>;
};

export const useConnections = create<Connections>((set, get) => ({
  open: false,
  setOpen: (open) => set({ open }),
  problem: "",
  connecting: [],

  async load() {
    try {
      const connections: Connection[] = await (await ask("GET")).json();
      const on = connections.filter((c) => c.state === "connected");
      const done = started.get().filter((s) => on.some((c) => c.slug === s));
      started.set(started.get().filter((s) => !done.includes(s)));
      set({ connections, connecting: started.get(), problem: "" });
      for (const app of APPS)
        if (done.includes(app.slug)) showConnected(app, get().open);
      for (const app of APPS) {
        const state = connections.find((c) => c.slug === app.slug)?.state;
        if (state !== "expired") {
          if (told.delete(app.slug)) hideExpired(app);
        } else if (!told.has(app.slug) && !started.get().includes(app.slug)) {
          told.add(app.slug);
          showExpired(app, () => get().connect(app));
        }
      }
    } catch (error) {
      set({ problem: (error as Error).message });
    }
  },

  async connect({ slug }) {
    // Opened during the click itself, or the browser blocks it. The address follows when we have it.
    const login = window.open("", "", WINDOW);
    set({ busy: slug, problem: "" });
    try {
      const { url } = await (await ask("POST", slug)).json();
      expectLogin(slug);
      if (login) {
        login.opener = null; // the app's page gets no handle on ours
        login.location.replace(url);
      } else window.location.assign(url);
    } catch (error) {
      login?.close();
      set({ problem: (error as Error).message });
    }
    set({ busy: undefined });
  },

  async disconnect({ slug }) {
    set({ busy: slug, problem: "" });
    try {
      await ask("DELETE", slug);
      set({ connections: get().connections?.filter((c) => c.slug !== slug) });
    } catch (error) {
      set({ problem: (error as Error).message });
    }
    set({ busy: undefined });
  },
}));

/** A login has begun, or has just ended: from now on this app is "connecting". */
function expectLogin(slug: string) {
  started.set([...new Set([...started.get(), slug])]);
  useConnections.setState({ connecting: started.get() });
  const app = APPS.find((a) => a.slug === slug);
  if (app && told.delete(slug)) hideExpired(app);
}

let askUntil = 0;
let asking = false;
/** Asks again until every started login is connected. After `ms` it gives up, and an expired app says so again. */
async function askUntilConnected(ms: number) {
  askUntil = Math.max(askUntil, Date.now() + ms);
  if (asking) return;
  asking = true;
  const { load } = useConnections.getState();
  await load();
  while (started.get().length && Date.now() < askUntil) {
    await new Promise((resolve) => setTimeout(resolve, ASK_AGAIN));
    await load();
  }
  asking = false;
  askUntil = 0;
  if (!started.get().length) return;
  started.set([]);
  await load();
}

/** Loads the apps, and looks again when a login may have finished or an app may have expired. Used once, by the sidebar. */
export function useFreshConnections() {
  useEffect(() => {
    const { load } = useConnections.getState();
    let last = Date.now();
    const look = () => {
      last = Date.now();
      load();
    };
    const onFocus = () => {
      if (started.get().length) askUntilConnected(CAME_BACK);
      else if (useConnections.getState().open || Date.now() - last > LOOK_AGAIN)
        look();
    };
    if (started.get().length) askUntilConnected(LOGIN_DONE);
    else look();
    const timer = setInterval(() => {
      if (!document.hidden) look();
    }, LOOK_AGAIN);
    const channel = new BroadcastChannel(CHANNEL);
    channel.onmessage = ({ data }) => {
      expectLogin(data);
      askUntilConnected(LOGIN_DONE);
    };
    window.addEventListener("focus", onFocus);
    return () => {
      clearInterval(timer);
      channel.close();
      window.removeEventListener("focus", onFocus);
    };
  }, []);
}

/** Apps whose login was started in this tab. Kept in the tab, because the login can replace our page. */
const KEY = "connecting";
const started = {
  get: () => (sessionStorage.getItem(KEY) ?? "").split(",").filter(Boolean),
  set: (slugs: string[]) => sessionStorage.setItem(KEY, slugs.join(",")),
};

const problemOf = (status?: number) =>
  status === 503
    ? "Add COMPOSIO_API_KEY to the .env file and start Aikya again."
    : status === 401
      ? "You are logged out. Reload the page to log in."
      : "Your apps can't be reached right now.";

async function ask(method: string, slug = "") {
  const path = slug ? `/api/connections/${slug}` : "/api/connections";
  const res = await fetch(path, { method }).catch(() => null);
  if (!res?.ok) throw new Error(problemOf(res?.status));
  return res;
}

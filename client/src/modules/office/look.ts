// How the user set up the office: the furniture and the picture behind the rooms.
// Saved for the company in the database, so it is the same after a restart and in another browser.
import { toast } from "sonner";
import { create } from "zustand";
import {
  type BackgroundId,
  DEFAULT_BACKGROUND,
  isBackground,
} from "./backgrounds";
import type { Placed, PlaceId } from "./decor";

type Look = {
  placed: Placed;
  background: BackgroundId;
};

const DEFAULT: Look = { placed: {}, background: DEFAULT_BACKGROUND };

// changes are not saved before the saved look has arrived: they would overwrite it
let loaded = false;
let queue: Promise<unknown> = Promise.resolve();

/** One save at a time, so an older one can never land after a newer one. */
function save() {
  if (!loaded) return;
  queue = queue.then(async () => {
    const { placed, background } = useLook.getState();
    const res = await fetch("/api/office", {
      method: "PUT",
      body: JSON.stringify({ placed, background }),
    }).catch(() => null);
    if (!res?.ok) toast.error("Couldn't save your office. Try again.");
  });
}

export const useLook = create<
  Look & {
    place: (place: PlaceId, item: string | null) => void;
    setBackground: (background: Look["background"]) => void;
    /** Everything at once. Without a background the current one stays. False: the office has not loaded yet. */
    replaceDesign: (design: {
      placed: Placed;
      background?: BackgroundId;
    }) => boolean;
  }
>()((set) => ({
  ...DEFAULT,
  place: (place, item) => {
    set((s) => ({ placed: { ...s.placed, [place]: item } }));
    save();
  },
  replaceDesign: (design) => {
    if (!loaded) return false;
    set((s) => ({
      placed: design.placed,
      background: design.background ?? s.background,
    }));
    save();
    return true;
  },
  setBackground: (background) => {
    set({ background });
    save();
  },
}));

/** What earlier versions kept in this browser only. Read once, to move it to the database. */
function fromBrowser(): Look | null {
  const decor = localStorage.getItem("office-decor");
  const background = localStorage.getItem("office-background");
  if (!decor && !background) return null;
  return {
    placed: decor ? (JSON.parse(decor).state?.placed ?? {}) : {},
    background: isBackground(background) ? background : DEFAULT.background,
  };
}

export async function loadLook() {
  loaded = false;
  try {
    await queue; // a change made just before leaving the page is saved first
    const res = await fetch("/api/office");
    if (!res.ok) throw new Error(await res.text());
    const stored: Look | null = await res.json();
    // a picture that is not offered any more
    if (stored && !isBackground(stored.background))
      stored.background = DEFAULT_BACKGROUND;
    const old = stored ? null : fromBrowser();
    useLook.setState(stored ?? old ?? DEFAULT);
    loaded = true;
    if (old) save();
    localStorage.removeItem("office-decor");
    localStorage.removeItem("office-background");
  } catch {
    toast.error("Couldn't load your office. Reload the page.");
  }
}

import { create } from "zustand";

/** Seconds the doors of the Vault take to open. */
export const DOOR_TIME = 0.8;

/** Which dialog is open over the office: the welcome one, or the Vault (with one of its files open). */
type Open = { is: "welcome" } | { is: "vault"; file?: string } | null;

let waiting: ReturnType<typeof setTimeout> | undefined;

export const useOfficeDialog = create<{
  open: Open;
  /** the doors of the Vault in the office are open */
  unlocked: boolean;
  /** goes up with every file that is saved, so the Vault can show it */
  saves: number;
  show: (open: Open) => void;
  /** Opens the doors, and then the dialog with what is inside. */
  openVault: (file?: string) => void;
  noteSave: () => void;
}>((set, get) => ({
  open: null,
  unlocked: false,
  saves: 0,
  show: (open) => {
    clearTimeout(waiting);
    set({ open, unlocked: open?.is === "vault" });
  },
  openVault: (file) => {
    if (get().unlocked) return; // it is opening already
    set({ open: null, unlocked: true });
    waiting = setTimeout(
      () => set({ open: { is: "vault", file } }),
      DOOR_TIME * 1000,
    );
  },
  noteSave: () => set((s) => ({ saves: s.saves + 1 })),
}));

import { create } from "zustand";

/** Full view: the page takes the whole window, so the breadcrumbs go and the sidebar shrinks to its rail.
 *  The header buttons stay. */
export const useFullView = create<{
  full: boolean;
  setFull: (full: boolean) => void;
}>((set) => ({
  full: false,
  setFull: (full) => set({ full }),
}));

/** The style button in the header: "asked" goes up with every click, and the office opens or closes its panel. */
export const useStyleButton = create<{ asked: number; ask: () => void }>(
  (set) => ({
    asked: 0,
    ask: () => set((s) => ({ asked: s.asked + 1 })),
  }),
);

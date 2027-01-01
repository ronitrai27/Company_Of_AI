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

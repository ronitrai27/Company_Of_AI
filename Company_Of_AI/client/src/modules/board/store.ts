// The whiteboard in the browser. No model is asked for anything here: a card that was saved is a card on the board.
// `unwritten` are the cards that came in while you look at the office. The Manager walks to the board and writes them
// there (office/Manager.tsx), and until that moment the picture on the wall does not show them.
import { useCallback } from "react";
import { create } from "zustand";
import { useStream } from "@/modules/activity/useStream";
import { Board, type Card } from "./types";

type State = {
  /** null: not loaded yet */
  cards: Card[] | null;
  unwritten: string[];
  receive: (cards: Card[]) => void;
  /** They are on the wall now. */
  written: () => void;
};

export const useBoard = create<State>((set) => ({
  cards: null,
  unwritten: [],
  receive: (cards) =>
    set((s) => {
      const known = new Set(s.cards?.map((c) => c.id));
      // the first load is no news: those were written before you came
      const fresh = s.cards ? cards.filter((c) => !known.has(c.id)) : [];
      return { cards, unwritten: [...s.unwritten, ...fresh.map((c) => c.id)] };
    }),
  written: () => set((s) => (s.unwritten.length ? { unwritten: [] } : s)),
}));

/** Keeps the board up to date while the office is on screen. */
export function useBoardLive() {
  const receive = useBoard((s) => s.receive);
  useStream(
    "/api/board",
    "board",
    useCallback((data) => receive(Board.parse(data)), [receive]),
  );
}

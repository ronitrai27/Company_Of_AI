// The documents someone added to a form. Each one is read as soon as it is added.
import { useEffect, useRef, useState } from "react";
import { MAX_FILES } from "./limits";
import {
  type Progress,
  ReadError,
  type ReadResult,
  readDocument,
} from "./read";

export type Doc = Progress & {
  id: number;
  name: string;
  state: "reading" | "locked" | "done" | "error";
  /** the last password did not open it */
  wrong?: boolean;
  problem?: string;
  result?: ReadResult;
};

type Job = {
  stop: AbortController;
  finished: Promise<void>;
  unlock?: (password: string) => void;
};

export function useDocuments() {
  const [docs, setDocs] = useState<Doc[]>([]);
  const jobs = useRef(new Map<number, Job>());
  const texts = useRef(new Map<number, { name: string; text: string }>());
  const ids = useRef(0);

  // closing the dialog stops everything
  useEffect(() => {
    const all = jobs.current;
    return () => {
      for (const job of all.values()) job.stop.abort();
    };
  }, []);

  const change = (id: number, news: Partial<Doc>) =>
    setDocs((all) => all.map((d) => (d.id === id ? { ...d, ...news } : d)));

  function add(files: File[]) {
    for (const file of files.slice(0, MAX_FILES - docs.length)) {
      const id = ++ids.current;
      const stop = new AbortController();
      const job: Job = { stop, finished: Promise.resolve() };
      setDocs((all) => [
        ...all,
        {
          id,
          name: file.name,
          state: "reading",
          done: 0,
          total: 0,
          scanning: false,
        },
      ]);
      const least = new Promise((resolve) => setTimeout(resolve, 900)); // so the eye can follow
      job.finished = readDocument(file, {
        signal: stop.signal,
        onProgress: (progress) => change(id, progress),
        onPassword: (wrong) => {
          change(id, { state: "locked", wrong });
          return new Promise((resolve) => {
            job.unlock = (password) => {
              change(id, { state: "reading" });
              resolve(password);
            };
          });
        },
      }).then(
        async (result) => {
          await least;
          if (stop.signal.aborted) return;
          texts.current.set(id, { name: file.name, text: result.text });
          change(id, { state: "done", result });
        },
        (error) => {
          if (stop.signal.aborted) return;
          if (!(error instanceof ReadError)) console.error(error);
          change(id, {
            state: "error",
            problem:
              error instanceof ReadError
                ? error.message
                : "This file couldn't be read.",
          });
        },
      );
      jobs.current.set(id, job);
    }
  }

  return {
    docs,
    add,
    remove(id: number) {
      jobs.current.get(id)?.stop.abort();
      jobs.current.delete(id);
      texts.current.delete(id);
      setDocs((all) => all.filter((d) => d.id !== id));
    },
    unlock: (id: number, password: string) =>
      jobs.current.get(id)?.unlock?.(password),
    /** Waits until every document is read, and gives their texts. */
    async finish() {
      await Promise.all([...jobs.current.values()].map((job) => job.finished));
      return [...texts.current.values()];
    },
  };
}

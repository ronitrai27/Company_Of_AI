// The user's own background picture. It stays in this browser (IndexedDB), nothing is sent to the server.
// Hosted setups will keep it in AWS S3 later: only this file has to change then.
import { toast } from "sonner";
import { create } from "zustand";

const STORE = "pictures";
const KEY = "background";
const MAX_BYTES = 20 * 1024 * 1024;
const MAX_WIDTH = 2560;

async function run<T>(
  mode: IDBTransactionMode,
  action: (store: IDBObjectStore) => IDBRequest<T>,
) {
  const db = await new Promise<IDBDatabase>((resolve, reject) => {
    const open = indexedDB.open("office", 1);
    open.onupgradeneeded = () => open.result.createObjectStore(STORE);
    open.onsuccess = () => resolve(open.result);
    open.onerror = () => reject(open.error);
  });
  try {
    return await new Promise<T>((resolve, reject) => {
      const tx = db.transaction(STORE, mode);
      const request = action(tx.objectStore(STORE));
      tx.oncomplete = () => resolve(request.result);
      tx.onerror = tx.onabort = () => reject(tx.error);
    });
  } finally {
    db.close();
  }
}

/** Makes a big photo smaller, so the office stays quick. */
async function shrink(file: File) {
  const image = await createImageBitmap(file);
  const scale = Math.min(1, MAX_WIDTH / image.width);
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  canvas.getContext("2d")?.drawImage(image, 0, 0, canvas.width, canvas.height);
  image.close();
  return new Promise<Blob>((resolve, reject) =>
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("no picture"))),
      "image/webp",
      0.9,
    ),
  );
}

export const useUpload = create<{
  /** address of the picture, null when there is none */
  url: string | null;
  load: () => Promise<void>;
  /** true when the picture was saved */
  add: (file: File) => Promise<boolean>;
  remove: () => Promise<void>;
}>()((set, get) => {
  const show = (blob: Blob | null) => {
    const old = get().url;
    if (old) URL.revokeObjectURL(old);
    set({ url: blob ? URL.createObjectURL(blob) : null });
  };
  return {
    url: null,
    load: async () => {
      try {
        const blob = await run<Blob | undefined>("readonly", (s) => s.get(KEY));
        show(blob ?? null);
      } catch {
        toast.error("Couldn't load your picture.");
      }
    },
    add: async (file) => {
      if (
        !["image/jpeg", "image/png", "image/webp"].includes(file.type) ||
        file.size > MAX_BYTES
      ) {
        toast.error("Choose a JPG, PNG or WebP picture up to 20 MB.");
        return false;
      }
      try {
        const blob = await shrink(file);
        await run("readwrite", (s) => s.put(blob, KEY));
        show(blob);
        return true;
      } catch {
        toast.error("Couldn't save that picture. Try another one.");
        return false;
      }
    },
    remove: async () => {
      try {
        await run("readwrite", (s) => s.delete(KEY));
        show(null);
      } catch {
        toast.error("Couldn't remove your picture. Try again.");
      }
    },
  };
});

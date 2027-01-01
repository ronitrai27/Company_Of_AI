// What the founder fills in on the welcome dialog, checked the same way in the browser and on the server.
export type Intro = {
  name: string;
  description: string;
  /** a website, or a GitHub or GitLab page. Empty if there is none */
  link: string;
  /** the text of their documents; the files themselves stay in the browser */
  documents: { name: string; text: string }[];
};

export const MAX_NAME = 80;
export const MAX_DESCRIPTION = 1000;

/** What the server says while it works, one JSON object per line. */
export type Step =
  | { step: "link"; ok: boolean }
  | { step: "write" }
  | { step: "done"; file: import("@/modules/vault/files").VaultFile }
  | { step: "failed" };

/** "acme.com" -> "https://acme.com/". Null if it is not a web address. */
export function cleanLink(value: string): string | null {
  const text = value.trim();
  const full = /^[a-z][a-z\d+.-]*:/i.test(text) ? text : `https://${text}`;
  const url = URL.parse(full);
  if (!url || !/^https?:$/.test(url.protocol)) return null;
  if (url.username || url.password || /\s/.test(text)) return null;
  return /^[^.]+(\.[^.]+)+$/.test(url.hostname) ? url.href : null;
}

export function linkKind(link: string): "github" | "gitlab" | "website" {
  const host = URL.parse(cleanLink(link) ?? "")?.hostname.replace(/^www\./, "");
  if (host === "github.com") return "github";
  return host === "gitlab.com" ? "gitlab" : "website";
}

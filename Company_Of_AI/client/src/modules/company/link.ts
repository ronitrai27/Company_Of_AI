// Server only. Reads the founder's link: a GitHub or GitLab page, or the one web page they gave.
import { fetchPublic } from "./fetch-public";
import { linkKind } from "./intro";

const MAX_TEXT = 100_000;

/** Null if it could not be read. */
export async function readLink(link: string): Promise<string | null> {
  const readers = { github, gitlab, website };
  try {
    const url = new URL(link);
    let text = await readers[linkKind(link)](url).catch(() => "");
    // GitHub's and GitLab's own answers can run out for the hour; then their web page has to do
    if (!text.trim()) text = await website(url);
    text = text.trim();
    return text.length > 40 ? text.slice(0, MAX_TEXT) : null;
  } catch (error) {
    console.warn("The link could not be read:", String(error));
    return null;
  }
}

const json = async (url: string) => JSON.parse(await fetchPublic(url));

async function github({ pathname }: URL) {
  const [owner, name] = pathname.split("/").filter(Boolean);
  if (!owner) throw new Error("not a GitHub user or repository");
  const api = "https://api.github.com";
  const who = encodeURIComponent(owner);

  if (!name) {
    const [user, repos] = await Promise.all([
      json(`${api}/users/${who}`),
      json(`${api}/users/${who}/repos?sort=pushed&per_page=20`),
    ]);
    return about(
      [user.name ?? owner, user.bio, user.company, user.blog],
      repos.map(
        (r: { name: string; description: string | null }) =>
          `- ${r.name}: ${r.description ?? ""}`,
      ),
    );
  }
  const repo = `${who}/${encodeURIComponent(name.replace(/\.git$/, ""))}`;
  const [info, readme] = await Promise.all([
    // GitHub allows few questions per hour without an account; the README does not count
    json(`${api}/repos/${repo}`).catch(() => ({})),
    firstOf(
      ["README.md", "readme.md", "README.rst", "README"].map(
        (file) => `https://raw.githubusercontent.com/${repo}/HEAD/${file}`,
      ),
    ),
  ]);
  return about(
    [
      info.full_name ?? `${owner}/${name}`,
      info.description,
      info.homepage,
      info.topics?.join(", "),
    ],
    [readme],
  );
}

async function gitlab({ pathname }: URL) {
  const path = pathname.split("/-/")[0].replace(/^\/|\/$|\.git\/?$/g, "");
  if (!path) throw new Error("not a GitLab group or project");
  const id = encodeURIComponent(path);
  const api = "https://gitlab.com/api/v4";

  const project = await json(`${api}/projects/${id}`).catch(() => null);
  if (!project) {
    const group = await json(`${api}/groups/${id}`);
    return about([group.full_name, group.description], []);
  }
  const readme = await firstOf(
    ["README.md", "readme.md", "README.rst", "README"].map(
      (file) => `${api}/projects/${id}/repository/files/${file}/raw?ref=HEAD`,
    ),
  );
  return about(
    [
      project.name_with_namespace,
      project.description,
      project.topics?.join(", "),
    ],
    [readme],
  );
}

const about = (facts: (string | null | undefined)[], more: string[]) =>
  [...facts, ...more].filter(Boolean).join("\n");

async function firstOf(urls: string[]) {
  for (const url of urls) {
    const text = await fetchPublic(url).catch(() => "");
    if (text) return text;
  }
  return "";
}

const website = async (url: URL) => pageText(await fetchPublic(url.href));

/** The words of a web page: its description for search engines, then what is on it. */
export function pageText(html: string): string {
  const title = html.match(/<title[^>]*>([^<]*)/i)?.[1];
  const metas = [...html.matchAll(/<meta\s[^>]*>/gi)].flatMap(([tag]) =>
    /(name|property)\s*=\s*["']?(description|og:description|og:title|keywords)\b/i.test(
      tag,
    )
      ? (tag.match(/content\s*=\s*(["'])([\s\S]*?)\1/i)?.[2] ?? [])
      : [],
  );
  // Facts written for search engines. Pages that are built by JavaScript often have only these.
  const facts = [
    ...html.matchAll(
      /<script[^>]*application\/ld\+json[^>]*>([\s\S]*?)<\/script/gi,
    ),
  ].map(([, data]) => data.replace(/\s+/g, " ").slice(0, 5000));

  const body = html
    .replace(/<!--[\s\S]*?-->/g, " ")
    .replace(
      /<(script|style|svg|template|noscript|head)\b[\s\S]*?<\/\1\s*>/gi,
      " ",
    )
    .replace(/<h([1-6])\b[^>]*>/gi, (_, level) => `\n\n${"#".repeat(level)} `)
    .replace(/<li\b[^>]*>/gi, "\n- ")
    .replace(
      /<(br|\/?(p|div|section|article|tr|ul|ol|header|footer|nav|h[1-6]))\b[^>]*>/gi,
      "\n",
    )
    .replace(/<[^>]*>/g, " ");

  const lines = decode([title, ...metas, body].filter(Boolean).join("\n"))
    .split("\n")
    .map((line) => line.replace(/\s+/g, " ").trim())
    .filter((line) => /[\p{L}\p{N}]/u.test(line));
  return [...new Set([...lines, ...facts])].join("\n"); // menus repeat themselves
}

const NAMED: Record<string, string> = {
  amp: "&",
  lt: "<",
  gt: ">",
  quot: '"',
  apos: "'",
  nbsp: " ",
  ndash: "–",
  mdash: "—",
  hellip: "…",
  rsquo: "’",
  lsquo: "‘",
  rdquo: "”",
  ldquo: "“",
  copy: "©",
  reg: "®",
  trade: "™",
  euro: "€",
  pound: "£",
};

const decode = (text: string) =>
  text.replace(/&(#x[\da-f]+|#\d+|\w+);/gi, (whole, code: string) => {
    if (code[0] !== "#") return NAMED[code] ?? whole;
    const n = /^#x/i.test(code)
      ? Number.parseInt(code.slice(2), 16)
      : Number(code.slice(1));
    return n > 0 && n <= 0x10ffff ? String.fromCodePoint(n) : "";
  });

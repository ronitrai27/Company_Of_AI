// POST an Intro: reads the link, lets GPT-6 Luna write company-info.md and saves it in the Vault.
// Answers with one JSON object per line (Step), so the dialog can show what is really happening.
// `?typed=1` saves only what the founder typed, without the model.
import { owner } from "@/modules/auth/session";
import {
  cleanLink,
  type Intro,
  MAX_DESCRIPTION,
  MAX_NAME,
  type Step,
} from "@/modules/company/intro";
import { readLink } from "@/modules/company/link";
import { companyInfo, writeProfile } from "@/modules/company/profile";
import { MAX_CHARS, MAX_FILES } from "@/modules/documents/limits";
import { COMPANY_INFO } from "@/modules/vault/files";
import { createFile, hasCompanyInfo } from "@/modules/vault/server";

// In this process only: enough for one server, move to Valkey when there are more
const recent = new Map<string, number[]>(); // tenant -> when it asked
const PER_TEN_MINUTES = 6;

export async function POST(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const intro = parseIntro(await request.json().catch(() => null));
  if (!intro) return new Response("invalid request", { status: 400 });
  if (await hasCompanyInfo(me))
    return new Response("there already is a company-info.md", { status: 409 });

  if (new URL(request.url).searchParams.has("typed"))
    return Response.json(
      await createFile(me, COMPANY_INFO, companyInfo(intro, null)),
    );

  const now = Date.now();
  const asked = (recent.get(me.tenantId) ?? []).filter(
    (t) => now - t < 600_000,
  );
  if (asked.length >= PER_TEN_MINUTES)
    return new Response("too many tries", { status: 429 });
  recent.set(me.tenantId, [...asked, now]);

  // The work goes on and the file is saved, also when the founder closes the page
  const steps = new ReadableStream({
    async start(controller) {
      const say = (step: Step) => {
        try {
          controller.enqueue(
            new TextEncoder().encode(`${JSON.stringify(step)}\n`),
          );
        } catch {} // nobody is listening any more
      };
      try {
        const linkText = intro.link ? await readLink(intro.link) : null;
        if (intro.link) say({ step: "link", ok: linkText !== null });
        say({ step: "write" });
        const profile = await writeProfile(intro, linkText);
        if (profile) {
          const content = companyInfo(intro, profile);
          say({
            step: "done",
            file: await createFile(me, COMPANY_INFO, content),
          });
        } else say({ step: "failed" });
      } catch (error) {
        console.error("company-info.md was not made", error);
        say({ step: "failed" });
      }
      try {
        controller.close();
      } catch {}
    },
  });
  return new Response(steps, {
    headers: {
      "content-type": "application/x-ndjson",
      "cache-control": "no-store",
      "x-accel-buffering": "no", // proxies must pass each line on at once
    },
  });
}

function parseIntro(value: unknown): Intro | null {
  if (!value || typeof value !== "object") return null;
  const { name, description, link, documents } = value as Record<
    string,
    unknown
  >;
  const text = (v: unknown, max: number): v is string =>
    typeof v === "string" && v.trim() !== "" && v.length <= max;
  if (!text(name, MAX_NAME) || !text(description, MAX_DESCRIPTION)) return null;
  if (typeof link !== "string" || link.length > 2000) return null;
  const clean = link.trim() ? cleanLink(link) : "";
  if (clean === null) return null;
  if (!Array.isArray(documents) || documents.length > MAX_FILES) return null;
  if (!documents.every((d) => text(d?.name, 300) && text(d?.text, MAX_CHARS)))
    return null;
  return {
    name: name.trim(),
    description: description.trim(),
    link: clean,
    documents: documents.map((d) => ({ name: d.name, text: d.text })),
  };
}

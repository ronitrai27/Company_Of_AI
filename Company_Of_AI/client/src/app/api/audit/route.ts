// GET: entries of the audit log, newest first. With ?format=csv everything that fits, as a file.
// Contract: Filter and Answer in shared/audit.schema.json
import { z } from "zod";
import { csvOf, type EntryType, TYPES } from "@/modules/audit/entry";
import { findEntries, PAGE, summary } from "@/modules/audit/server";
import { owner } from "@/modules/auth/session";

const seq = z.coerce.number().int().min(0).optional();
const Query = z.object({
  q: z.string().trim().max(200).default(""),
  who: z.string().max(40).optional(),
  type: z.enum(Object.keys(TYPES) as EntryType[]).optional(),
  from: z.iso.datetime().optional(),
  before: seq,
  after: seq,
  format: z.literal("csv").optional(),
});

export async function GET(request: Request) {
  const me = await owner();
  if (!me) return new Response("not logged in", { status: 401 });

  const query = Query.safeParse(
    Object.fromEntries(new URL(request.url).searchParams),
  );
  if (!query.success) return new Response("invalid filter", { status: 400 });
  const { format, ...filter } = query.data;

  if (format) {
    const { entries } = await findEntries(me, filter, Number.MAX_SAFE_INTEGER);
    // The mark at the start tells Excel that this is UTF-8
    return new Response(`\uFEFF${csvOf(entries)}`, {
      headers: {
        "content-type": "text/csv; charset=utf-8",
        "content-disposition": `attachment; filename="aikya-audit-log-${new Date().toISOString().slice(0, 10)}.csv"`,
      },
    });
  }
  const first = filter.before === undefined && filter.after === undefined;
  const [page, about] = await Promise.all([
    findEntries(me, filter, PAGE),
    first ? summary(me, filter) : {},
  ]);
  return Response.json({ ...page, ...about });
}

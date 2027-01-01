// Server only. Reads the audit log and adds what the founder does. server/policy adds what agents do.
import type { PoolClient } from "pg";
import type { Owner } from "@/modules/auth/session";
import { asTenant } from "@/modules/db/tenant";
import {
  type Detail,
  type Entry,
  type EntryType,
  type Filter,
  type FounderAction,
  fits,
} from "./entry";

/** Call it in the same transaction as the change, so one is never saved without the other. */
export const record = (
  db: PoolClient,
  { tenantId, userId }: Owner,
  action: FounderAction,
  detail: Detail,
) =>
  db.query(
    "INSERT INTO audit_log (tenant_id, actor, action, decision, detail) VALUES ($1, $2, $3, 'allowed', $4)",
    [tenantId, `user:${userId}`, action, detail],
  );

export const PAGE = 50;
const BATCH = 500;

const TYPE = `CASE WHEN l.actor NOT LIKE 'user:%' THEN CASE l.decision WHEN 'refused' THEN 'refused' ELSE 'work' END
  WHEN l.action LIKE 'approval.%' THEN 'work'
  WHEN l.action LIKE 'app.%' THEN 'apps' WHEN l.action LIKE 'agent.%' THEN 'agents' ELSE 'settings' END`;

// $1 the reader, $2 who, $3 since when
const FROM = `FROM audit_log l
  LEFT JOIN agents a ON l.actor = 'agent:' || a.id
  LEFT JOIN users u ON l.actor = 'user:' || u.id
  LEFT JOIN runs r ON r.id = (l.detail->>'run_id')::uuid
  LEFT JOIN sessions s ON s.id = r.session_id AND s.user_id = $1
 WHERE ($2::text IS NULL OR a.slug = $2 OR ($2 = 'you' AND l.actor = 'user:' || $1::uuid))
   AND ($3::timestamptz IS NULL OR l.created_at >= $3)`;

/** Newest first. Searching reads on until it has enough, because the words are only made in entry.ts. */
export function findEntries(me: Owner, filter: Filter, most: number) {
  return asTenant(me.tenantId, async (db) => {
    const found: Entry[] = [];
    let before = filter.before ?? null;
    const batch = filter.q ? BATCH : Math.min(most + 1, BATCH);
    while (found.length <= most) {
      const { rows } = await db.query<Entry>(
        `SELECT l.seq::float8 AS seq, (extract(epoch FROM l.created_at) * 1000)::float8 AS at,
                CASE WHEN l.actor LIKE 'user:%' THEN 'you' WHEN a.id IS NOT NULL THEN 'agent' ELSE 'unknown' END AS by,
                a.slug, coalesce(a.name, u.name, 'Unknown') AS name, ${TYPE} AS type,
                l.action, l.decision = 'refused' AS refused, l.reason, l.detail,
                CASE WHEN r.id IS NOT NULL THEN jsonb_build_object('session', s.id,
                  'title', CASE WHEN r.session_id IS NULL OR s.id IS NOT NULL THEN r.title END) END AS run
           ${FROM}
            AND ($4::text IS NULL OR ${TYPE} = $4)
            AND ($5::bigint IS NULL OR l.seq < $5) AND ($6::bigint IS NULL OR l.seq > $6)
          ORDER BY l.seq DESC LIMIT ${batch}`,
        [
          me.userId,
          filter.who ?? null,
          filter.from ?? null,
          filter.type ?? null,
          before,
          filter.after ?? null,
        ],
      );
      found.push(...rows.filter((row) => !filter.q || fits(row, filter.q)));
      if (rows.length < batch) break;
      before = rows[rows.length - 1].seq;
    }
    return { entries: found.slice(0, most), more: found.length > most };
  });
}

/** How many entries there are of each type, and whether nobody touched the log. */
export function summary(me: Owner, { who, from }: Filter) {
  return asTenant(me.tenantId, async (db) => {
    const { rows } = await db.query<{ type: EntryType; n: number }>(
      `SELECT ${TYPE} AS type, count(*)::int AS n ${FROM} GROUP BY 1`,
      [me.userId, who ?? null, from ?? null],
    );
    const broken = await db.query<{ at: number | null }>(
      "SELECT app.audit_broken_at()::float8 AS at",
    );
    return {
      counts: Object.fromEntries(rows.map((r) => [r.type, r.n])),
      brokenAt: broken.rows[0].at,
    };
  });
}

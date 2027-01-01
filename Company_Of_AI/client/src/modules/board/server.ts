// Server only. Reads the whiteboard of one company, as its tenant.
import { asTenant } from "@/modules/db/tenant";
import type { Card } from "./types";

const MOST = 50;

/** Oldest first, and always the newest cards when there are too many. */
export function loadBoard(tenantId: string): Promise<Card[]> {
  return asTenant(tenantId, async (db) => {
    const { rows } = await db.query<Card>(
      `SELECT c.id, c.title, c.brief AS goal, c.done_when AS "doneWhen", c.status, c.status_reason AS reason,
              c.for_role AS "forRole", owner.name AS owner, maker.name AS "madeBy",
              (extract(epoch FROM c.deadline) * 1000)::float8 AS deadline,
              (extract(epoch FROM c.created_at) * 1000)::float8 AS "createdAt"
         FROM cards c
         LEFT JOIN agents owner ON owner.id = c.owner_id
         LEFT JOIN agents maker ON maker.id = c.made_by
        WHERE c.status <> 'cancelled' ORDER BY c.created_at DESC LIMIT ${MOST}`,
    );
    return rows.reverse();
  });
}

// Server only. Runs queries as one company: row-level security (db/0001_core.sql) then shows and
// changes that company's rows and nothing else.
import { Pool, type PoolClient } from "pg";

const pool = new Pool({ connectionString: process.env.APP_DATABASE_URL });

export async function asTenant<T>(
  tenantId: string,
  run: (db: PoolClient) => Promise<T>,
) {
  const db = await pool.connect();
  try {
    await db.query("BEGIN");
    // `true` = only for this transaction, so the next user of this connection starts clean
    await db.query("SELECT set_config('app.tenant_id', $1, true)", [tenantId]);
    const result = await run(db);
    await db.query("COMMIT");
    return result;
  } catch (error) {
    await db.query("ROLLBACK");
    throw error;
  } finally {
    db.release();
  }
}

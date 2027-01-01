// Server only. The Vault's files, always as one company's tenant and one user.
import type { Owner } from "@/modules/auth/session";
import { asTenant } from "@/modules/db/tenant";
import { COMPANY_INFO, type VaultFile } from "./files";

type Row = { name: string; content: string; updated_at: Date };
const toFile = (row: Row): VaultFile => ({
  name: row.name,
  content: row.content,
  updatedAt: row.updated_at.toISOString(),
});

export function listFiles({ tenantId, userId }: Owner): Promise<VaultFile[]> {
  return asTenant(tenantId, async (db) => {
    const { rows } = await db.query<Row>(
      `SELECT name, content, updated_at FROM vault_files
       WHERE user_id = $1 ORDER BY created_at, name`,
      [userId],
    );
    return rows.map(toFile);
  });
}

export function hasCompanyInfo({ tenantId, userId }: Owner): Promise<boolean> {
  return asTenant(tenantId, async (db) => {
    const { rowCount } = await db.query(
      "SELECT 1 FROM vault_files WHERE user_id = $1 AND name = $2",
      [userId, COMPANY_INFO],
    );
    return rowCount === 1;
  });
}

/** Never replaces a file that is there: sending the form twice, or in two tabs, keeps the first one. */
export function createFile(
  { tenantId, userId }: Owner,
  name: string,
  content: string,
): Promise<VaultFile> {
  return asTenant(tenantId, async (db) => {
    await db.query(
      `INSERT INTO vault_files (tenant_id, user_id, name, content) VALUES ($1, $2, $3, $4)
       ON CONFLICT DO NOTHING`,
      [tenantId, userId, name, content],
    );
    const { rows } = await db.query<Row>(
      `SELECT name, content, updated_at FROM vault_files
       WHERE user_id = $1 AND name = $2`,
      [userId, name],
    );
    return toFile(rows[0]);
  });
}

/** Null if the file changed since `file.updatedAt`, or does not exist. */
export function updateFile(
  { tenantId, userId }: Owner,
  file: VaultFile,
): Promise<VaultFile | null> {
  return asTenant(tenantId, async (db) => {
    const { rows } = await db.query<Row>(
      `UPDATE vault_files SET content = $3, updated_at = now()
       WHERE user_id = $1 AND name = $2
         AND date_trunc('milliseconds', updated_at) = $4::timestamptz
       RETURNING name, content, updated_at`,
      [userId, file.name, file.content, file.updatedAt],
    );
    return rows[0] ? toFile(rows[0]) : null;
  });
}

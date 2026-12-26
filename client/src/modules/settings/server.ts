// Server only. Reads and saves a company's settings, always as that company's tenant.
import { asTenant } from "@/modules/db/tenant";
import { DEFAULTS, type Settings } from "./options";

/** Null if the company never saved any. A setting added later starts with its default. */
export function loadSettings(tenantId: string): Promise<Settings | null> {
  return asTenant(tenantId, async (db) => {
    const { rows } = await db.query<{ settings: Partial<Settings> }>(
      "SELECT settings FROM company_settings",
    );
    return rows[0] ? { ...DEFAULTS, ...rows[0].settings } : null;
  });
}

export function saveSettings(tenantId: string, settings: Settings) {
  return asTenant(tenantId, (db) =>
    db.query(
      `INSERT INTO company_settings (tenant_id, settings) VALUES ($1, $2)
       ON CONFLICT (tenant_id) DO UPDATE
         SET settings = EXCLUDED.settings, updated_at = now()`,
      [tenantId, settings],
    ),
  );
}

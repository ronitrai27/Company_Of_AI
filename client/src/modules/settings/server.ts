// Server only. Reads and saves a company's settings, always as that company's tenant.
import { changesOf } from "@/modules/audit/entry";
import { record } from "@/modules/audit/server";
import type { Owner } from "@/modules/auth/session";
import { asTenant } from "@/modules/db/tenant";
import { DEFAULTS, type Settings } from "./options";
import { currentZone } from "./times";

/** Null if the company never saved any. A setting added later starts with its default. */
export function loadSettings(tenantId: string): Promise<Settings | null> {
  return asTenant(tenantId, async (db) => {
    const { rows } = await db.query<{ settings: Partial<Settings> }>(
      "SELECT settings FROM company_settings",
    );
    return rows[0] ? { ...DEFAULTS, ...rows[0].settings } : null;
  });
}

/** Settings never saved: "Friday 17:00" still has to mean the founder's Friday, not the one in London. */
export function startTimeZone(tenantId: string, timeZone: string) {
  return asTenant(tenantId, (db) =>
    db.query(
      "INSERT INTO company_settings (tenant_id, settings) VALUES ($1, $2) ON CONFLICT DO NOTHING",
      [tenantId, { timeZone: currentZone(timeZone) }],
    ),
  );
}

export function saveSettings(me: Owner, settings: Settings) {
  return asTenant(me.tenantId, async (db) => {
    const { rows } = await db.query<{ settings: Partial<Settings> }>(
      "SELECT settings FROM company_settings FOR UPDATE",
    );
    await db.query(
      `INSERT INTO company_settings (tenant_id, settings) VALUES ($1, $2)
       ON CONFLICT (tenant_id) DO UPDATE
         SET settings = company_settings.settings || EXCLUDED.settings, updated_at = now()`, // keeps "models"
      [me.tenantId, settings],
    );
    const changes = changesOf({ ...DEFAULTS, ...rows[0]?.settings }, settings);
    if (changes.length) await record(db, me, "settings.changed", { changes });
  });
}

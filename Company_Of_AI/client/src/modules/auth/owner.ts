// Server only. AIKYA is run by the person who uses it, so there is one owner and no sign-up.
//   On your own computer: no password needed, unless the owner set one.
//   On a server: a one-time link from the server's logs, then a password.
// scripts/reset-password.mjs runs this file with plain Node, so it imports nothing from the app.
import { createHmac, timingSafeEqual } from "node:crypto";
import { Pool } from "pg";

// Tables live in the `auth` schema (db/0003_auth.sql). This role can reach nothing else.
export const pool = new Pool({
  connectionString: process.env.AUTH_DATABASE_URL,
  options: "-c search_path=auth",
});

export const MAX_OWNER_NAME = 60;
export const MIN_PASSWORD = 10;
export const MAX_PASSWORD = 128;

/** Where people open the app. */
export const address = () =>
  new URL(process.env.BETTER_AUTH_URL || "http://localhost:3000");

const LOCAL = /^(localhost|127\.0\.0\.1|\[::1\])$/;

/** True when the app is only for the computer it runs on. */
export const isLocal = () => LOCAL.test(address().hostname);

/** Did the request come from the app's own page? Stops other websites, and a wrong BETTER_AUTH_URL. */
export function fromOwnPage(headers: Headers) {
  if (headers.get("origin") !== address().origin) return false;
  // Without a password the address is the only lock, so the address asked for must be this computer too
  const host = headers.get("host")?.replace(/:\d+$/, "") ?? "";
  return !isLocal() || LOCAL.test(host);
}

export type Owner = {
  id: string;
  name: string;
  updatedAt: Date;
  password: string | null; // hashed
};

export async function getOwner(): Promise<Owner | null> {
  const { rows } = await pool.query<Owner>(
    `SELECT u.id, u.name, u."updatedAt", a.password FROM "user" u
     LEFT JOIN account a ON a."userId" = u.id AND a."providerId" = 'owner'
     WHERE u."isOwner"`,
  );
  return rows[0] ?? null;
}

/** Null when a password is already set: then nobody can take over. Ends every older login. */
export async function claimOwner(name: string, hash: string | null) {
  const db = await pool.connect();
  try {
    await db.query("BEGIN");
    const { rows } = await db.query<{ id: string }>(
      "SELECT claim_owner($1) AS id",
      [name],
    );
    const { id } = rows[0];
    // Checked after claim_owner, which holds a lock until COMMIT
    const taken = await db.query(
      `SELECT 1 FROM account WHERE "userId" = $1 AND "providerId" = 'owner'`,
      [id],
    );
    if (taken.rowCount) {
      await db.query("ROLLBACK");
      return null;
    }
    await db.query(`DELETE FROM account WHERE "userId" = $1`, [id]); // an old email or Google login
    await db.query("DELETE FROM session");
    if (hash)
      await db.query(
        `INSERT INTO account ("accountId", "providerId", "userId", password, "updatedAt")
         VALUES ($1, 'owner', $2, $3, now())`,
        [id, id, hash],
      );
    await db.query("COMMIT");
    return id;
  } catch (error) {
    await db.query("ROLLBACK");
    throw error;
  } finally {
    db.release();
  }
}

/** The one-time code for setting a password on a server. It changes when the owner changes. */
export async function setupCode() {
  const secret = process.env.BETTER_AUTH_SECRET;
  if (!secret) throw new Error("BETTER_AUTH_SECRET is not set");
  const owner = await getOwner();
  return createHmac("sha256", secret)
    .update(`setup:${owner?.id}:${owner?.updatedAt.getTime()}`)
    .digest("hex")
    .slice(0, 32);
}

export async function isSetupCode(given: string) {
  const [a, b] = [Buffer.from(given.trim()), Buffer.from(await setupCode())];
  return a.length === b.length && timingSafeEqual(a, b);
}

export const setupLink = async () =>
  `${address().origin}/auth?code=${await setupCode()}`;

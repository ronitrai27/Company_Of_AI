// Forgot the password? Removes it, logs everyone out and prints a new setup link. Nothing else is touched.
//   docker compose exec web node scripts/reset-password.mjs        (development: node scripts/reset-password.mjs)
import { existsSync, readFileSync } from "node:fs";

if (existsSync("../.env")) process.loadEnvFile("../.env");
// compose.yaml keeps a generated secret here when none is given
if (!process.env.BETTER_AUTH_SECRET && existsSync("/data/auth-secret"))
  process.env.BETTER_AUTH_SECRET = readFileSync("/data/auth-secret", "utf8");

// Node would print a note about loading a .ts file, right above the link
process.removeAllListeners("warning");
const { address, getOwner, isLocal, pool, setupLink } = await import(
  "../src/modules/auth/owner.ts"
);
const owner = await getOwner();
if (owner) {
  await pool.query(`DELETE FROM account WHERE "userId" = $1`, [owner.id]);
  await pool.query("DELETE FROM session");
  // a new date makes a new code, so older links stop working
  await pool.query(`UPDATE "user" SET "updatedAt" = now() WHERE id = $1`, [
    owner.id,
  ]);
}
console.log(
  isLocal()
    ? `The password is gone. Open ${address().origin}/auth`
    : `Choose a new password here:\n\n  ${await setupLink()}\n`,
);
await pool.end();

import { betterAuth } from "better-auth";
import { anonymous, jwt } from "better-auth/plugins";
import { Pool } from "pg";

// Tables live in the `auth` schema (db/0003_auth.sql). This role can reach nothing else.
const pool = new Pool({
  connectionString: process.env.AUTH_DATABASE_URL,
  options: "-c search_path=auth",
});

const { GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET } = process.env;

export const auth = betterAuth({
  database: pool,
  advanced: { database: { generateId: "uuid" } },
  emailAndPassword: { enabled: true },
  account: { encryptOAuthTokens: true },
  socialProviders:
    GOOGLE_CLIENT_ID && GOOGLE_CLIENT_SECRET
      ? {
          google: {
            clientId: GOOGLE_CLIENT_ID,
            clientSecret: GOOGLE_CLIENT_SECRET,
            prompt: "select_account",
          },
        }
      : {},
  user: {
    // Both are filled in by the database when the account is created, never by the browser.
    additionalFields: {
      tenantId: { type: "string", required: false, input: false },
      memberId: { type: "string", required: false, input: false },
    },
  },
  plugins: [
    anonymous({
      generateName: () => "Guest",
      // A guest who signs up keeps the workspace they were already using.
      onLinkAccount: async ({ anonymousUser, newUser }) => {
        await pool.query("SELECT auth.keep_guest_workspace($1, $2)", [
          anonymousUser.user.id,
          newUser.user.id,
        ]);
      },
    }),
    // The short-lived token the Rust gateway checks. Contract: shared/auth-token.schema.json
    jwt({
      jwt: {
        audience: "aikya-gateway",
        expirationTime: "10m",
        getSubject: ({ user }) => user.memberId,
        definePayload: ({ user }) => ({
          tenant_id: user.tenantId,
          guest: Boolean(user.isAnonymous),
        }),
      },
    }),
  ],
});

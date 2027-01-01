import { betterAuth } from "better-auth";
import { jwt } from "better-auth/plugins";
import { pool } from "./owner";
import { ownerLogin } from "./plugin";

const DAY = 60 * 60 * 24;

export const auth = betterAuth({
  database: pool,
  advanced: { database: { generateId: "uuid" } },
  session: { expiresIn: 30 * DAY, updateAge: DAY },
  user: {
    // All filled in by the database when the owner is created, never by the browser.
    additionalFields: {
      tenantId: { type: "string", required: false, input: false },
      memberId: { type: "string", required: false, input: false },
      isAnonymous: { type: "boolean", required: false, input: false },
    },
  },
  plugins: [
    ownerLogin(),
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

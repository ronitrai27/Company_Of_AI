// The two ways in, as Better Auth endpoints: /api/auth/owner/setup and /api/auth/owner/enter.
// Better Auth keeps doing the sessions, the cookies, the password hashing and the gateway's tokens.
import type { BetterAuthPlugin } from "better-auth";
import { APIError, createAuthEndpoint } from "better-auth/api";
import { setSessionCookie } from "better-auth/cookies";
import { z } from "zod";
import {
  claimOwner,
  fromOwnPage,
  getOwner,
  isLocal,
  isSetupCode,
  MAX_OWNER_NAME,
  MAX_PASSWORD,
  MIN_PASSWORD,
} from "./owner";
import { callerOf, forget, mayTry } from "./tries";

const refuse = (code: string) =>
  new APIError("FORBIDDEN", { code, message: code });

/** Checks both endpoints share. Returns who is calling, for counting tries. */
function check(headers: Headers | undefined) {
  if (!headers || !fromOwnPage(headers)) throw refuse("WRONG_ADDRESS");
  const caller = callerOf(headers);
  if (!mayTry(caller)) throw refuse("TOO_MANY_TRIES");
  return caller;
}

export const ownerLogin = () =>
  ({
    id: "owner",
    endpoints: {
      setupOwner: createAuthEndpoint(
        "/owner/setup",
        {
          method: "POST",
          requireHeaders: true,
          body: z.object({
            name: z.string().trim().min(1).max(MAX_OWNER_NAME),
            password: z.string().max(MAX_PASSWORD).default(""),
            code: z.string().max(200).default(""),
          }),
        },
        async (ctx) => {
          const { name, password, code } = ctx.body;
          const caller = check(ctx.headers);
          if (!isLocal() && !(await isSetupCode(code)))
            throw refuse("WRONG_CODE");
          if (password ? password.length < MIN_PASSWORD : !isLocal())
            throw refuse("PASSWORD_TOO_SHORT");

          const hash = password
            ? await ctx.context.password.hash(password)
            : null;
          const id = await claimOwner(name, hash);
          if (!id) throw refuse("ALREADY_SET_UP");
          await logIn(ctx, id);
          forget(caller);
          return ctx.json({ ok: true });
        },
      ),
      enterOwner: createAuthEndpoint(
        "/owner/enter",
        {
          method: "POST",
          requireHeaders: true,
          body: z.object({
            password: z.string().max(MAX_PASSWORD).default(""),
          }),
        },
        async (ctx) => {
          const caller = check(ctx.headers);
          const owner = await getOwner();
          if (!owner || (!owner.password && !isLocal()))
            throw refuse("NOT_SET_UP");
          if (
            owner.password &&
            !(await ctx.context.password.verify({
              hash: owner.password,
              password: ctx.body.password,
            }))
          )
            throw refuse("WRONG_PASSWORD");
          await logIn(ctx, owner.id);
          forget(caller);
          return ctx.json({ ok: true });
        },
      ),
    },
  }) satisfies BetterAuthPlugin;

async function logIn(ctx: Parameters<typeof setSessionCookie>[0], id: string) {
  const user = await ctx.context.internalAdapter.findUserById(id);
  if (!user) throw refuse("NOT_SET_UP");
  const session = await ctx.context.internalAdapter.createSession(id);
  await setSessionCookie(ctx, { session, user });
}

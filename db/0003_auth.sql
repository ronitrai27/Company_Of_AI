-- Login. These tables belong to Better Auth (client/src/modules/auth/server.ts), so their names and
-- columns are the ones it expects. They have no row-level security: logging in happens before we know
-- the tenant. Instead they sit in their own schema, and only auth_user can open it.

-- migrate.py gives auth_user its login password.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'auth_user') THEN
    CREATE ROLE auth_user NOLOGIN;
  END IF;
END $$;

CREATE SCHEMA auth;

CREATE TABLE auth."user" (
  "id"            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "name"          text NOT NULL,
  "email"         text NOT NULL UNIQUE,
  "emailVerified" boolean NOT NULL,
  "image"         text,
  "createdAt"     timestamptz NOT NULL DEFAULT now(),
  "updatedAt"     timestamptz NOT NULL DEFAULT now(),
  "isAnonymous"   boolean, -- true for guests
  -- Who this login is in the app: one row of public.users.
  "tenantId"      uuid NOT NULL,
  "memberId"      uuid NOT NULL,
  FOREIGN KEY ("tenantId", "memberId") REFERENCES public.users (tenant_id, id)
);

CREATE TABLE auth."session" (
  "id"        uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "expiresAt" timestamptz NOT NULL,
  "token"     text NOT NULL UNIQUE,
  "createdAt" timestamptz NOT NULL DEFAULT now(),
  "updatedAt" timestamptz NOT NULL,
  "ipAddress" text,
  "userAgent" text,
  "userId"    uuid NOT NULL REFERENCES auth."user" ("id") ON DELETE CASCADE
);
CREATE INDEX ON auth."session" ("userId");

-- One row per way to log in: a password, or a Google account.
CREATE TABLE auth."account" (
  "id"                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "accountId"             text NOT NULL,
  "providerId"            text NOT NULL,
  "userId"                uuid NOT NULL REFERENCES auth."user" ("id") ON DELETE CASCADE,
  "accessToken"           text,
  "refreshToken"          text,
  "idToken"               text,
  "accessTokenExpiresAt"  timestamptz,
  "refreshTokenExpiresAt" timestamptz,
  "scope"                 text,
  "password"              text, -- hashed
  "createdAt"             timestamptz NOT NULL DEFAULT now(),
  "updatedAt"             timestamptz NOT NULL
);
CREATE INDEX ON auth."account" ("userId");

CREATE TABLE auth."verification" (
  "id"         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "identifier" text NOT NULL,
  "value"      text NOT NULL,
  "expiresAt"  timestamptz NOT NULL,
  "createdAt"  timestamptz NOT NULL DEFAULT now(),
  "updatedAt"  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON auth."verification" ("identifier");

-- Keys that sign the tokens the Rust gateway checks. privateKey is encrypted with BETTER_AUTH_SECRET.
CREATE TABLE auth."jwks" (
  "id"         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "publicKey"  text NOT NULL,
  "privateKey" text NOT NULL,
  "createdAt"  timestamptz NOT NULL,
  "expiresAt"  timestamptz,
  "alg"        text,
  "crv"        text
);

-- Every new login gets a workspace (tenant + member) in the same transaction, so a half-made
-- account cannot exist. Runs as the owner because auth_user cannot touch the app's tables.
CREATE FUNCTION auth.create_workspace() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
  NEW."tenantId" := uuidv7();
  NEW."memberId" := uuidv7();
  PERFORM set_config('app.tenant_id', NEW."tenantId"::text, true);
  INSERT INTO public.tenants (id, name) VALUES (NEW."tenantId", NEW."name" || '''s company');
  INSERT INTO public.users (tenant_id, id, name, email)
  VALUES (NEW."tenantId", NEW."memberId", NEW."name",
          CASE WHEN NEW."isAnonymous" THEN NULL ELSE NEW."email" END); -- a guest's email is made up
  RETURN NEW;
END $$;

CREATE TRIGGER create_workspace BEFORE INSERT ON auth."user"
  FOR EACH ROW EXECUTE FUNCTION auth.create_workspace();

-- A guest signed up or logged in: hand their workspace to the real account. If that account already
-- has work of its own, nothing changes and it keeps its own workspace.
CREATE FUNCTION auth.keep_guest_workspace(guest_id uuid, account_id uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
  guest   auth."user";
  account auth."user";
BEGIN
  SELECT * INTO guest FROM auth."user" WHERE id = guest_id AND "isAnonymous" FOR UPDATE;
  SELECT * INTO account FROM auth."user" WHERE id = account_id AND "isAnonymous" IS NOT TRUE FOR UPDATE;
  IF guest.id IS NULL OR account.id IS NULL OR guest."tenantId" = account."tenantId" THEN
    RETURN;
  END IF;

  UPDATE auth."user" SET "tenantId" = guest."tenantId", "memberId" = guest."memberId" WHERE id = account.id;

  -- Only an empty workspace can be deleted; anything in it still points at the tenant.
  PERFORM set_config('app.tenant_id', account."tenantId"::text, true);
  DELETE FROM public.users WHERE tenant_id = account."tenantId" AND id = account."memberId";
  DELETE FROM public.tenants WHERE id = account."tenantId";

  PERFORM set_config('app.tenant_id', guest."tenantId"::text, true);
  UPDATE public.tenants SET name = account."name" || '''s company' WHERE id = guest."tenantId";
  UPDATE public.users SET name = account."name", email = account."email"
  WHERE tenant_id = guest."tenantId" AND id = guest."memberId";
EXCEPTION WHEN foreign_key_violation THEN
  NULL; -- the account's workspace was not empty: everything above is undone
END $$;

REVOKE EXECUTE ON FUNCTION auth.create_workspace(), auth.keep_guest_workspace(uuid, uuid) FROM PUBLIC;

GRANT USAGE ON SCHEMA auth TO auth_user;
GRANT EXECUTE ON FUNCTION auth.keep_guest_workspace(uuid, uuid) TO auth_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON auth."session", auth."account", auth."verification", auth."jwks" TO auth_user;
GRANT SELECT, INSERT, DELETE ON auth."user" TO auth_user;
-- Not tenantId or memberId: a bug in the web app must not be able to move someone into another tenant.
GRANT UPDATE ("name", "email", "emailVerified", "image", "updatedAt", "isAnonymous") ON auth."user" TO auth_user;

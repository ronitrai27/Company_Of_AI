-- One owner per installation, instead of open sign-up, Google and guests. People run AIKYA themselves,
-- so the first person to set it up owns it (client/src/modules/auth/owner.ts).

ALTER TABLE auth."user" ADD COLUMN "isOwner" boolean NOT NULL DEFAULT false;
CREATE UNIQUE INDEX one_owner ON auth."user" ("isOwner") WHERE "isOwner";

-- Makes the owner and returns their id. An installation that was used before this change keeps its work:
-- the login with a company-info.md becomes the owner, or else the one used last. Other old logins stay in
-- the database but can no longer be opened.
CREATE FUNCTION auth.claim_owner(owner_name text) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
  old      auth."user";
  chosen   auth."user";
  owner_id uuid;
BEGIN
  PERFORM pg_advisory_xact_lock(7201413); -- two browsers at the same moment
  SELECT * INTO chosen FROM auth."user" WHERE "isOwner";

  IF chosen.id IS NULL THEN
    FOR old IN
      SELECT u.* FROM auth."user" u
      ORDER BY (SELECT max(s."updatedAt") FROM auth."session" s WHERE s."userId" = u.id) DESC NULLS LAST,
               u."createdAt" DESC
    LOOP
      IF chosen.id IS NULL THEN chosen := old; END IF;
      PERFORM set_config('app.tenant_id', old."tenantId"::text, true); -- row-level security: one company at a time
      IF EXISTS (SELECT 1 FROM public.vault_files WHERE user_id = old."memberId" AND name = 'company-info.md') THEN
        chosen := old;
        EXIT;
      END IF;
    END LOOP;
  END IF;

  IF chosen.id IS NULL THEN
    INSERT INTO auth."user" ("name", "email", "emailVerified", "isAnonymous", "isOwner")
    VALUES (owner_name, 'owner@localhost', false, false, true) -- Better Auth needs an email; nothing is ever sent to it
    RETURNING id INTO owner_id;
    RETURN owner_id;
  END IF;

  UPDATE auth."user"
  SET "name" = owner_name, "isOwner" = true, "isAnonymous" = false, "updatedAt" = now(),
      "email" = CASE WHEN "isAnonymous" THEN 'owner@localhost' ELSE "email" END -- a guest's email was made up
  WHERE id = chosen.id;
  PERFORM set_config('app.tenant_id', chosen."tenantId"::text, true);
  UPDATE public.users SET name = owner_name WHERE tenant_id = chosen."tenantId" AND id = chosen."memberId";
  UPDATE public.tenants SET name = owner_name || '''s company'
  WHERE id = chosen."tenantId" AND name = chosen."name" || '''s company';
  RETURN chosen.id;
END $$;

REVOKE EXECUTE ON FUNCTION auth.claim_owner(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth.claim_owner(text) TO auth_user;

-- Only claim_owner makes logins now.
REVOKE INSERT, DELETE ON auth."user" FROM auth_user;
DROP FUNCTION auth.keep_guest_workspace(uuid, uuid);

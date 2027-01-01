-- The files in the office Vault. Text only (Markdown), one set per user.
-- The first one is company-info.md: what the founder told us about the company, read by every agent.
-- The shape is shared/vault-file.schema.json.

CREATE TABLE vault_files (
  tenant_id  uuid NOT NULL REFERENCES tenants (id),
  user_id    uuid NOT NULL,
  name       text NOT NULL CHECK (name ~ '^[a-z0-9][a-z0-9-]{0,60}\.md$'),
  content    text NOT NULL CHECK (length(content) BETWEEN 1 AND 200000),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, user_id, name),
  FOREIGN KEY (tenant_id, user_id) REFERENCES users (tenant_id, id)
);
SELECT app.protect('vault_files');

GRANT SELECT ON vault_files TO app_user, app_privacy;
GRANT INSERT, UPDATE (content, updated_at) ON vault_files TO app_user;
GRANT DELETE ON vault_files TO app_privacy;

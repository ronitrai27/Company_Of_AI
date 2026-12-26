-- The limits and permissions a company sets for its agents: budgets, retries, approvals.
-- One row per company, and only once something was changed; until then the defaults apply.
-- The shape is shared/company-settings.schema.json.

CREATE TABLE company_settings (
  tenant_id  uuid PRIMARY KEY REFERENCES tenants (id),
  settings   jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(settings) = 'object'),
  updated_at timestamptz NOT NULL DEFAULT now()
);
SELECT app.protect('company_settings');

GRANT SELECT ON company_settings TO app_user, app_privacy;
GRANT INSERT, UPDATE ON company_settings TO app_user;

-- How each company has set up its office: the furniture it chose and the picture behind the rooms.
-- One row per company, and only once something was changed; until then the app uses its defaults.

CREATE TABLE office_settings (
  tenant_id  uuid PRIMARY KEY REFERENCES tenants (id),
  placed     jsonb NOT NULL DEFAULT '{}',
  background text NOT NULL DEFAULT 'white',
  updated_at timestamptz NOT NULL DEFAULT now()
);
SELECT app.protect('office_settings');

GRANT SELECT ON office_settings TO app_user, app_privacy;
GRANT INSERT, UPDATE ON office_settings TO app_user;

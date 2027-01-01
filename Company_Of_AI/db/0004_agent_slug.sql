-- The office characters. `slug` says which character a row belongs to ('rox', 'sara', ...), so a
-- company has at most one row per character and saving twice is the same as saving once.
-- The row only exists once the user has changed something; until then the app uses its defaults.

ALTER TABLE agents ADD COLUMN slug text;
ALTER TABLE agents ADD CONSTRAINT agents_tenant_slug_key UNIQUE (tenant_id, slug);

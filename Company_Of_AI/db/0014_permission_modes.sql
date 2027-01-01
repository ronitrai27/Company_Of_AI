-- Every kind of action can now be on allow, ask or never, and ask is what a company starts with.
-- Two old values are set back to ask, because nobody chose them for what they mean now: "allow" for drafts used
-- to mean "written, not sent" and now also sends. Both were the default, saved along with any other change.
-- How often a step is tried again, or work goes back for fixes, is ours to decide, so those settings are gone.

UPDATE company_settings
   SET settings = settings - 'retries' - 'fixRounds'
                  || CASE settings ->> 'drafts' WHEN 'allow' THEN '{"drafts": "ask"}' ELSE '{}' END::jsonb
                  || CASE settings ->> 'edits' WHEN 'allow' THEN '{"edits": "ask"}' ELSE '{}' END::jsonb,
       updated_at = now();

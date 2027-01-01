-- The office always has a picture behind it: Sky unless the user chose another. White and Sea Glass are not offered any more.
ALTER TABLE office_settings ALTER COLUMN background SET DEFAULT 'sky';
UPDATE office_settings SET background = 'sky' WHERE background IN ('white', 'sea-glass');

-- UX Brief A section 4 (location data repair): canonical country column.
-- `country` = English short country name (one spelling each, vocabulary in
-- medconf-scraper/data/location_vocab.json). Filled by medconf-scraper/location.py on every scrape
-- write and by tools/repair_location.py for existing rows. NULL = unknown (never guessed).
-- Additive and idempotent. The directory_events view, directory_facets and home_preview are
-- NOT touched here (UX-A section 4.6 ships them separately).
-- Apply with: cd medconf-scraper && ./.venv/bin/python apply_migration.py ../supabase/migrations/20261204000002_conferences_country.sql
SET LOCAL lock_timeout = '10s';
ALTER TABLE public.conferences ADD COLUMN IF NOT EXISTS country text;
CREATE INDEX IF NOT EXISTS conferences_country_idx ON public.conferences (country);

ALTER TABLE public.course_sessions ADD COLUMN IF NOT EXISTS country text;
CREATE INDEX IF NOT EXISTS course_sessions_country_idx ON public.course_sessions (country);

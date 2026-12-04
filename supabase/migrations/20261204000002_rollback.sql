-- Rollback of 20261204000002_conferences_country.sql.
-- Data caveat: the country values are dropped with the columns; they are fully derivable again
-- (re-run medconf-scraper/tools/repair_location.py --apply after re-applying the migration).
-- Run this BEFORE rolling back any view/function that selects `country`.
DROP INDEX IF EXISTS public.course_sessions_country_idx;
ALTER TABLE public.course_sessions DROP COLUMN IF EXISTS country;
DROP INDEX IF EXISTS public.conferences_country_idx;
ALTER TABLE public.conferences DROP COLUMN IF EXISTS country;

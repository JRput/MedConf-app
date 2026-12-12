-- VP2 (owner 2026-12-11, "Venue - full and clear"): the venue's street address in its own column.
-- conferences.venue_address = the address part of the venue the scraper read whole from the event's own page (schema.org
-- PostalAddress, or the street / postcode / county segments after the venue name on the labelled venue line, or the page's
-- "Address:" line). venue_name keeps the building / place name; city / region / country stay in their columns.
-- NULL = not read (never guessed). Written only by medconf-scraper/database.py through the data contract (evidence + holding
-- table like venue_name). course_sessions are NOT touched (Level 2: session venues stay as read; VP3 shows the parent only).
-- Additive and idempotent; RLS unchanged (the existing conferences policies cover the new column). The preview RPCs
-- (event_preview / home_preview) and the directory_events view are NOT changed here (website ticket VP3).
-- Apply with: cd medconf-scraper && ./.venv/bin/python apply_migration.py ../supabase/migrations/20261212000000_venue_address.sql
SET LOCAL lock_timeout = '10s';
ALTER TABLE public.conferences ADD COLUMN IF NOT EXISTS venue_address text;
COMMENT ON COLUMN public.conferences.venue_address IS
  'VP2: street address of the venue read whole from the event''s own page (schema.org PostalAddress / labelled venue or address line); NULL = not read.';

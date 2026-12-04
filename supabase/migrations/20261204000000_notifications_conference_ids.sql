-- ============================================================
-- notifications.conference_ids (UX brief A section 1, 2026-12-04)
-- Batched specialty alerts ("N new Oncology events") now record the ids they counted, so the website
-- can show only the events that are still live and hide a notification whose events are all gone
-- (deleted or archived). Plain integer[] with no foreign key: an array cannot carry one, and a
-- deleted conference must simply stop being "live", not block or cascade anything.
-- Nullable: every existing row and every non-batched notification keeps NULL = "no id list, show as is".
-- No RLS or grant change: the owner-only policies on notifications already cover every column.
-- Idempotent. Applied with medconf-scraper/apply_migration.py. No BEGIN/COMMIT.
-- ============================================================

SET LOCAL lock_timeout = '10s';

ALTER TABLE public.notifications
  ADD COLUMN IF NOT EXISTS conference_ids integer[];

COMMENT ON COLUMN public.notifications.conference_ids IS
  'Conference ids a batched notification advertises (new_in_specialty). NULL = no list. The website hides the row when none of them is live.';

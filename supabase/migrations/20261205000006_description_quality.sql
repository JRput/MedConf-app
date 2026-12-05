-- Description quality code (UX_ROADMAP/TICKET_DESCRIPTIONS.md, Fix 1 wiring).
-- conferences.description_quality: reason code of the text currently stored in `description`, written by the
-- scraper insert/update path (database.py) from description_quality.check_description: 'ok' or one of
-- empty, junk_markup, wrong_edition, template, fees_admin, other_event, truncated, too_thin,
-- contains_logistics. NULL = not checked yet (no bulk backfill: rows get a code only when the scraper or a
-- later tool writes them). description_checked_at: when that code was last written.
-- NOT exposed: directory_events, home_preview(), event_preview(), sitemap_events() and every grant are
-- untouched. No default, no constraint (the code list may grow).
SET LOCAL lock_timeout = '10s';

ALTER TABLE public.conferences
  ADD COLUMN IF NOT EXISTS description_quality text,
  ADD COLUMN IF NOT EXISTS description_checked_at timestamptz;

COMMENT ON COLUMN public.conferences.description_quality IS
  'Reason code of the stored description (ok | empty | junk_markup | wrong_edition | template | fees_admin | other_event | truncated | too_thin | contains_logistics); NULL = not checked. Internal: not in directory_events or any anon function.';
COMMENT ON COLUMN public.conferences.description_checked_at IS
  'When description_quality was last written.';

-- 20261206000001: failed description attempts per event (owner 2026-12-06: a failure is recorded with its code and retried
-- when the page fingerprint changes, or after a cooldown of about one night, at most 3 tries — never every night forever).
SET LOCAL lock_timeout = '10s';
ALTER TABLE public.event_page_text ADD COLUMN IF NOT EXISTS desc_attempts smallint NOT NULL DEFAULT 0;

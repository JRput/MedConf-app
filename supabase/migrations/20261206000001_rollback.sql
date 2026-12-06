-- Rollback of 20261206000001_event_page_text_attempts.sql
SET LOCAL lock_timeout = '10s';
ALTER TABLE public.event_page_text DROP COLUMN IF EXISTS desc_attempts;

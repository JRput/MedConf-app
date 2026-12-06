-- Rollback of 20261206000000_event_page_text.sql: drops the stored page texts (they are re-read by the next scrape).
SET LOCAL lock_timeout = '10s';
DROP TABLE IF EXISTS public.event_page_text;

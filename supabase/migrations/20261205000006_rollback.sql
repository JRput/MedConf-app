-- Rollback of 20261205000006_description_quality.sql: drops the two columns (nothing depends on them).
SET LOCAL lock_timeout = '10s';
ALTER TABLE public.conferences DROP COLUMN IF EXISTS description_quality, DROP COLUMN IF EXISTS description_checked_at;

-- Rollback of 20261213000008_landing_events.sql. No BEGIN/COMMIT (the applier wraps).
-- Drops the one function the migration added. No table, data, policy or grant on any other object is touched.
-- Deploy order: the website tolerates the function being absent (PGRST202 -> empty list + noindex), so the
-- rollback is safe with the website code still deployed.
SET LOCAL lock_timeout = '10s';

DROP FUNCTION IF EXISTS public.landing_events(text, text, text[]);

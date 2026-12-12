-- Rollback of 20261213000003.
SET LOCAL lock_timeout = '10s';
DROP TRIGGER IF EXISTS saved_conferences_server_saved_at ON public.saved_conferences;
DROP FUNCTION IF EXISTS public.saved_conferences_server_saved_at();

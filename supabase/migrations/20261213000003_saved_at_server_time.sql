-- 20261213000003 (automated security review of 20261213000002): saved_conferences.saved_at is server time for website users.
-- The INSERT policy lets a signed-in user send any saved_at; my_attendable_events trusts saved_at to decide whether an
-- archived event was saved while it was live. A BEFORE INSERT trigger now stamps now() for every request that is not the
-- service role (scraper tools / restores keep their value). No data changes; no policy or grant changes.
SET LOCAL lock_timeout = '10s';

CREATE OR REPLACE FUNCTION public.saved_conferences_server_saved_at()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = public, pg_temp
AS $$
BEGIN
  IF current_user NOT IN ('postgres', 'supabase_admin', 'service_role')
     AND COALESCE(current_setting('request.jwt.claims', true)::jsonb ->> 'role', '') <> 'service_role' THEN
    NEW.saved_at := now();
  END IF;
  RETURN NEW;
END $$;

REVOKE ALL ON FUNCTION public.saved_conferences_server_saved_at() FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS saved_conferences_server_saved_at ON public.saved_conferences;
CREATE TRIGGER saved_conferences_server_saved_at
  BEFORE INSERT ON public.saved_conferences
  FOR EACH ROW EXECUTE FUNCTION public.saved_conferences_server_saved_at();

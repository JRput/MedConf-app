BEGIN;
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
DO $$
DECLARE u uuid; cid int; got date;
BEGIN
  SELECT sc.user_id INTO u FROM public.saved_conferences sc LIMIT 1;
  SELECT c.id INTO cid FROM public.conferences c
   WHERE c.archived AND NOT EXISTS (SELECT 1 FROM public.saved_conferences x WHERE x.user_id = u AND x.conference_id = c.id) LIMIT 1;
  PERFORM set_config('request.jwt.claims', json_build_object('sub', u, 'role', 'authenticated')::text, true);
  SET LOCAL ROLE authenticated;
  INSERT INTO public.saved_conferences (user_id, conference_id, saved_at) VALUES (u, cid, '2020-01-01');
  SELECT saved_at::date INTO got FROM public.saved_conferences WHERE user_id = u AND conference_id = cid;
  IF got <> current_date THEN RAISE EXCEPTION 'FAIL: back-dated saved_at kept (%)', got; END IF;
  IF EXISTS (SELECT 1 FROM public.my_attendable_events(730) e WHERE e.id = cid) THEN
    RAISE EXCEPTION 'FAIL: archived event saved today is returned';
  END IF;
  RESET ROLE;
END $$;
ROLLBACK;

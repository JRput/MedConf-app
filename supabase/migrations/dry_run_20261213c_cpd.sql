BEGIN;
-- 20261213000002: my_attendable_events returns an archived saved event only when it has ended and was saved no later than
-- the day after its end (automated security review: saved_conferences INSERT accepts any conference id, so an archived /
-- hidden row's snapshot could be read by saving its id). Same signature, columns and grants.
SET LOCAL lock_timeout = '10s';

CREATE OR REPLACE FUNCTION public.my_attendable_events(p_days integer DEFAULT 365)
RETURNS TABLE (
  id               integer,
  conference_name  text,
  start_date       date,
  end_date         date,
  venue_name       text,
  city             text,
  country          text,
  event_format     text,
  event_type       text,
  specialty        text,
  cpd_points       integer,
  organiser_name   text,
  society          text,
  archived         boolean
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
#variable_conflict use_column
DECLARE
  v_uid  uuid := auth.uid();
  v_days integer := LEAST(GREATEST(COALESCE(p_days, 365), 0), 730);
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Sign in required' USING ERRCODE = '42501';
  END IF;

  RETURN QUERY
  -- explicit casts: the result type is the contract, whatever width the live columns carry
  SELECT c.id::integer,
         c.conference_name::text,
         c.start_date::date,
         c.end_date::date,
         c.venue_name::text,
         c.city::text,
         c.country::text,
         c.event_format::text,
         c.event_type::text,
         c.specialty::text,
         c.cpd_points::integer,
         c.organiser_name::text,
         s.society::text,
         COALESCE(c.archived, FALSE)::boolean
    FROM public.saved_conferences sc
    JOIN public.conferences c ON c.id = sc.conference_id
    LEFT JOIN public.scraper_sources s ON s.id = c.source_id
   WHERE sc.user_id = v_uid
     AND c.start_date IS NOT NULL
     AND c.start_date <= current_date
     AND c.is_on_demand IS NOT TRUE
     AND COALESCE(c.end_date, c.start_date) >= current_date - v_days
     -- 20261213000002 (security review): an ARCHIVED row only when the event has ended and the user saved it no later
     -- than the day after it ended - saving an old / hidden event id now reveals nothing, and an event archived for
     -- another reason before its end (cancelled, hidden) never prompts "Did you attend?"
     AND (c.archived IS NOT TRUE
          OR (COALESCE(c.end_date, c.start_date) < current_date
              AND sc.saved_at IS NOT NULL
              AND sc.saved_at::date <= COALESCE(c.end_date, c.start_date) + 1))
   ORDER BY COALESCE(c.end_date, c.start_date) DESC, c.id DESC
   LIMIT 500;
END $$;

REVOKE ALL ON FUNCTION public.my_attendable_events(integer) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.my_attendable_events(integer) TO authenticated;
DO $$
DECLARE u uuid; n_old int; n_new int; n_arch_late int;
BEGIN
  -- throwaway: a saved row made today for an event archived long ago must not be returned
  SELECT sc.user_id INTO u FROM public.saved_conferences sc LIMIT 1;
  IF u IS NULL THEN RAISE NOTICE 'no saves'; RETURN; END IF;
  INSERT INTO public.saved_conferences (user_id, conference_id, saved_at)
  SELECT u, c.id, now() FROM public.conferences c
   WHERE c.archived AND COALESCE(c.end_date, c.start_date) < current_date - 10
     AND NOT EXISTS (SELECT 1 FROM public.saved_conferences x WHERE x.user_id = u AND x.conference_id = c.id)
   LIMIT 1;
  PERFORM set_config('request.jwt.claims', json_build_object('sub', u, 'role', 'authenticated')::text, true);
  SET LOCAL ROLE authenticated;
  SELECT count(*) INTO n_arch_late FROM public.my_attendable_events(730) e
    JOIN public.saved_conferences sc ON sc.conference_id = e.id AND sc.user_id = u
   WHERE e.archived AND sc.saved_at::date > COALESCE(e.end_date, e.start_date) + 1;
  IF n_arch_late <> 0 THEN RAISE EXCEPTION 'FAIL: archived event saved after it ended was returned (%)', n_arch_late; END IF;
  RESET ROLE;
END $$;
ROLLBACK;

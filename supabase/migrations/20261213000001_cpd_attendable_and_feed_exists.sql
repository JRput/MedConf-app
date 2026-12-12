-- ============================================================
-- CPD "Did you attend?" after the event + feed token existence (UX Brief D fix wave D-FX1) -- 2026-12-13
--   Why: the nightly archive_expired_conferences() archives every non-on-demand row whose end_date has passed, and
--   both directory_events and the authenticated RLS on conferences read archived = FALSE only. So once an event was
--   over, the /saved "Did you attend?" prompts and the dashboard "Log your CPD" card (fed from those live-only reads)
--   never showed it. The existing RLS on conferences is NOT changed; the caller's own saved events are read through
--   one bounded definer function instead.
--
--   1. public.my_attendable_events(p_days integer DEFAULT 365)
--        SECURITY DEFINER, STABLE, search_path public, pg_temp; auth.uid() (NULL -> 'Sign in required', 42501);
--        EXECUTE for authenticated only (not anon, not PUBLIC).
--        Rows: the CALLER's saved_conferences joined to conferences, archived rows INCLUDED, where
--          start_date <= current_date (started), is_on_demand is not TRUE (start_date there is an access deadline),
--          and COALESCE(end_date, start_date) >= current_date - p_days (ended within the window, or still running).
--        p_days: NULL -> 365; clamped to 0..730.  Order: latest end first, then id DESC.  At most 500 rows.
--        Columns: only what a CPD entry snapshot needs + a society short code + the archived flag (the website links
--        to the event page only while it exists). NEVER a fee, tier, currency, user id, email or another user's row.
--   2. public.calendar_feed_token_exists(p_token uuid) -> boolean
--        SECURITY DEFINER, STABLE, search_path public, pg_temp; EXECUTE for anon + authenticated. TRUE when the token
--        is a current feed token, FALSE otherwise (NULL -> FALSE). No other output, nothing written. The feed route
--        calls it only when calendar_feed_events() returned zero rows, so a valid link with no saved live events
--        answers 200 with an empty calendar while an unknown / reset token still answers 404. (The feed function
--        already distinguishes a non-empty token from a guess; this adds no new oracle for a random uuid.)
-- No existing table, policy, grant or function is changed. Idempotent. No BEGIN/COMMIT (the applier wraps).
-- Rollback: 20261213000001_cpd_attendable_and_feed_exists_rollback.sql. Dry run: dry_run_20261213b_cpd.sql.
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- ------------------------------------------------------------
-- 1. my_attendable_events
-- ------------------------------------------------------------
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
   ORDER BY COALESCE(c.end_date, c.start_date) DESC, c.id DESC
   LIMIT 500;
END $$;

REVOKE ALL ON FUNCTION public.my_attendable_events(integer) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.my_attendable_events(integer) TO authenticated;

-- ------------------------------------------------------------
-- 2. calendar_feed_token_exists
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.calendar_feed_token_exists(p_token uuid)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
  SELECT p_token IS NOT NULL
     AND EXISTS (SELECT 1 FROM public.calendar_feed_tokens t WHERE t.token = p_token);
$$;

REVOKE ALL ON FUNCTION public.calendar_feed_token_exists(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.calendar_feed_token_exists(uuid) TO anon, authenticated;

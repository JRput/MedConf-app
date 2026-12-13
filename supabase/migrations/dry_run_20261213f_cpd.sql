-- GENERATED from 20261213000005_cpd_exclude_gone_archives.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes (migration text below is byte-identical to the file).
-- Prerequisites: 20261213000000 .. 20261213000004 applied (and conferences.last_detail_outcome from the Brief F migration).
-- Run as a role that can write auth.users and own the functions (the applier / postgres). Saves are inserted by that role,
-- so the saved_at trigger keeps the back-dated saved_at values.
-- Fixtures: ONE temporary auth user, 'dryrun://d2f/...' conferences + one course_session_history row per hub, all inside
-- this transaction and rolled back with it. Asserts: an archived, ended event saved while live is in the feed and in
-- my_attendable_events with last_detail_outcome 'ok' / NULL / 'failed' and NOT with 'error_page'; the same for an archived
-- hub in course_sessions_attendable; LIVE rows are returned whatever their outcome; signatures, grants unchanged.

BEGIN;

-- ============================================================
-- D2-FXB M1 (blind review of wave D2) -- 2026-12-13. A saved event archived because its page is gone (404/410) or says
-- cancelled (conferences.last_detail_outcome = 'error_page', set by the scraper -- see database.unlisted_future_verdict)
-- dropped out of the feed, then came back for 12 months once its end date passed, showed in the user's calendar as if it
-- had happened and could be logged as attended. CREATE OR REPLACE of three functions, same signatures, columns, grants and
-- caps; the ONLY change is one added condition in the ARCHIVED branch of each:
--     AND c.last_detail_outcome IS DISTINCT FROM 'error_page'
--   calendar_feed_events(uuid), my_attendable_events(integer), course_sessions_attendable(integer).
-- Live rows (archived IS NOT TRUE / FALSE) are unchanged. No table, data, policy or grant change. Idempotent.
-- No BEGIN/COMMIT (the applier wraps). Rollback: 20261213000005_cpd_exclude_gone_archives_rollback.sql.
-- Dry run: dry_run_20261213f_cpd.sql.
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- 1. calendar_feed_events
CREATE OR REPLACE FUNCTION public.calendar_feed_events(p_token uuid)
RETURNS TABLE (
  id                       integer,
  conference_name          text,
  start_date               date,
  end_date                 date,
  city                     text,
  region                   text,
  event_format             text,
  abstract_deadline        date,
  next_early_bird_deadline date
)
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
#variable_conflict use_column
DECLARE
  v_user   uuid;
  v_last   timestamptz;
  v_cutoff date := (current_date - interval '12 months')::date;
BEGIN
  IF p_token IS NULL THEN
    RETURN;
  END IF;

  SELECT t.user_id, t.last_used_at INTO v_user, v_last
    FROM public.calendar_feed_tokens t
   WHERE t.token = p_token;
  IF v_user IS NULL THEN
    RETURN;   -- unknown token: zero rows, nothing written
  END IF;

  -- At most one write per call, and none when the stamp is under 5 minutes old (feed readers poll).
  IF v_last IS NULL OR v_last < now() - interval '5 minutes' THEN
    BEGIN
      UPDATE public.calendar_feed_tokens t
         SET last_used_at = now()
       WHERE t.user_id = v_user
         AND t.token = p_token
         AND (t.last_used_at IS NULL OR t.last_used_at < now() - interval '5 minutes');
    EXCEPTION WHEN read_only_sql_transaction THEN
      NULL;   -- called through a read-only (GET) RPC: serve the feed, skip the stamp
    END;
  END IF;

  RETURN QUERY
  SELECT c.id,
         c.conference_name,
         c.start_date,
         c.end_date,
         c.city,
         c.region,
         c.event_format,
         c.abstract_deadline,
         eb.next_early_bird_deadline
    FROM public.saved_conferences sc
    JOIN public.conferences c ON c.id = sc.conference_id
    LEFT JOIN LATERAL (
      SELECT MIN(pt.early_bird_deadline) AS next_early_bird_deadline
        FROM public.pricing_tiers pt
       WHERE pt.conference_id = c.id AND pt.early_bird_deadline >= current_date
    ) eb ON true
   WHERE sc.user_id = v_user
     AND (
           -- live: undated, or dated within the 12-month window
           (c.archived = FALSE
            AND (COALESCE(c.end_date, c.start_date) IS NULL
                 OR COALESCE(c.end_date, c.start_date) >= v_cutoff))
           -- archived: ended within the window AND saved while it was live (20261213000002 rule)
        OR (c.archived = TRUE
            AND COALESCE(c.end_date, c.start_date) < current_date
            AND COALESCE(c.end_date, c.start_date) >= v_cutoff
            AND c.last_detail_outcome IS DISTINCT FROM 'error_page'   -- 20261213000005: gone / cancelled page never shows
            AND sc.saved_at IS NOT NULL
            AND sc.saved_at::date <= COALESCE(c.end_date, c.start_date) + 1)
         )
   ORDER BY GREATEST(c.start_date, c.end_date, c.abstract_deadline, eb.next_early_bird_deadline) DESC NULLS LAST,
            c.id DESC
   LIMIT 500;
END $$;

REVOKE ALL ON FUNCTION public.calendar_feed_events(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.calendar_feed_events(uuid) TO anon, authenticated;

-- 2. my_attendable_events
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
              AND c.last_detail_outcome IS DISTINCT FROM 'error_page'   -- 20261213000005: gone / cancelled page never shows
              AND sc.saved_at IS NOT NULL
              AND sc.saved_at::date <= COALESCE(c.end_date, c.start_date) + 1))
   ORDER BY COALESCE(c.end_date, c.start_date) DESC, c.id DESC
   LIMIT 500;
END $$;

REVOKE ALL ON FUNCTION public.my_attendable_events(integer) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.my_attendable_events(integer) TO authenticated;

-- 3. course_sessions_attendable
CREATE OR REPLACE FUNCTION public.course_sessions_attendable(p_conference_id integer)
RETURNS TABLE (
  session_key  text,
  start_date   date,
  end_date     date,
  start_time   text,
  venue_name   text,
  city         text,
  region       text,
  country      text
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
#variable_conflict use_column
DECLARE
  v_uid uuid := auth.uid();
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Sign in required' USING ERRCODE = '42501';
  END IF;
  IF p_conference_id IS NULL THEN
    RETURN;
  END IF;

  -- Gate: the conference exists, is a course hub, and is live or was saved by the caller while live.
  IF NOT EXISTS (
    SELECT 1
      FROM public.conferences c
     WHERE c.id = p_conference_id
       AND (EXISTS (SELECT 1 FROM public.course_sessions cs WHERE cs.course_id = c.id)
            OR EXISTS (SELECT 1 FROM public.course_session_history h WHERE h.course_id = c.id))
       AND (c.archived IS NOT TRUE
            OR EXISTS (SELECT 1
                         FROM public.saved_conferences sc
                        WHERE sc.user_id = v_uid
                          AND sc.conference_id = c.id
                          AND COALESCE(c.end_date, c.start_date) < current_date
                          AND c.last_detail_outcome IS DISTINCT FROM 'error_page'   -- 20261213000005
                          AND sc.saved_at IS NOT NULL
                          AND sc.saved_at::date <= COALESCE(c.end_date, c.start_date) + 1))
  ) THEN
    RETURN;   -- unknown, not a hub, or archived and not saved while live: same empty answer
  END IF;

  RETURN QUERY
  WITH s AS (
    SELECT h.session_id::text AS k, h.start_date AS sd, h.end_date AS ed, h.start_time AS st,
           h.venue_name AS vn, h.city AS ct, h.region AS rg, h.country AS cn, 0 AS pri, h.captured_at AS seen
      FROM public.course_session_history h
     WHERE h.course_id = p_conference_id
       AND h.start_date <= current_date
       AND h.start_date >= current_date - 365
    UNION ALL
    SELECT cs.id::text, cs.start_date::date, cs.end_date::date, cs.start_time::text,
           cs.venue_name::text, cs.city::text, cs.region::text, cs.country::text, 1, NULL::timestamptz
      FROM public.course_sessions cs
     WHERE cs.course_id = p_conference_id
       AND cs.start_date <= current_date
       AND cs.start_date >= current_date - 365
  ),
  by_id AS (       -- one row per session id, history first
    SELECT DISTINCT ON (s.k) s.*
      FROM s
     ORDER BY s.k, s.pri, s.seen NULLS LAST
  ),
  by_key AS (      -- one row per real session (the history table's natural key), history first, then first captured
    SELECT DISTINCT ON (b.sd, COALESCE(b.ed, b.sd), COALESCE(b.st, ''), COALESCE(b.vn, ''), COALESCE(b.ct, '')) b.*
      FROM by_id b
     ORDER BY b.sd, COALESCE(b.ed, b.sd), COALESCE(b.st, ''), COALESCE(b.vn, ''), COALESCE(b.ct, ''),
              b.pri, b.seen NULLS LAST, b.k
  )
  SELECT r.k, r.sd, r.ed, r.st, r.vn, r.ct, r.rg, r.cn
    FROM by_key r
   ORDER BY r.sd DESC, COALESCE(r.st, '') DESC, r.k
   LIMIT 100;
END $$;

REVOKE ALL ON FUNCTION public.course_sessions_attendable(integer) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.course_sessions_attendable(integer) TO authenticated;

CREATE TEMP TABLE t_u (id uuid);
INSERT INTO t_u VALUES (gen_random_uuid());
INSERT INTO auth.users (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u;
INSERT INTO public.user_profiles (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u ON CONFLICT (id) DO NOTHING;

CREATE TEMP TABLE t_ev (tag text PRIMARY KEY, id integer);
INSERT INTO public.conferences
  (conference_name, source_url, start_date, end_date, city, event_format, event_type, is_on_demand, archived, last_detail_outcome) VALUES
  ('DRYRUN D2F ok archived',      'dryrun://d2f/ok',   current_date - 41, current_date - 40, 'York',  'in_person', 'conference', false, true,  'ok'),
  ('DRYRUN D2F null archived',    'dryrun://d2f/nul',  current_date - 41, current_date - 40, 'Hull',  'in_person', 'conference', false, true,  NULL),
  ('DRYRUN D2F failed archived',  'dryrun://d2f/fail', current_date - 41, current_date - 40, 'Bath',  'in_person', 'conference', false, true,  'failed'),
  ('DRYRUN D2F gone archived',    'dryrun://d2f/gone', current_date - 41, current_date - 40, 'Leeds', 'in_person', 'conference', false, true,  'error_page'),
  ('DRYRUN D2F live error_page',  'dryrun://d2f/live', current_date - 11, current_date - 10, 'Ely',   'in_person', 'conference', false, false, 'error_page'),
  ('DRYRUN D2F hub ok archived',  'dryrun://d2f/hok',  current_date - 41, current_date - 40, NULL,    'in_person', 'course',     false, true,  'ok'),
  ('DRYRUN D2F hub gone archived','dryrun://d2f/hgone',current_date - 41, current_date - 40, NULL,    'in_person', 'course',     false, true,  'error_page');
INSERT INTO t_ev SELECT substr(source_url, 14), id FROM public.conferences WHERE source_url LIKE 'dryrun://d2f/%';
GRANT SELECT ON t_u TO authenticated, anon;
GRANT SELECT ON t_ev TO authenticated, anon;

INSERT INTO public.saved_conferences (user_id, conference_id, saved_at)
SELECT (SELECT id FROM t_u), e.id, (current_date - 100)::timestamptz FROM t_ev e;   -- all saved while live

INSERT INTO public.course_session_history (session_id, course_id, start_date, city)
SELECT gen_random_uuid(), e.id, current_date - 41, 'Derby' FROM t_ev e WHERE e.tag IN ('hok', 'hgone');

DO $$
DECLARE
  u uuid := (SELECT id FROM t_u);
  tok uuid; ids integer[]; att integer[]; n_ok int; n_gone int;
  e_ok integer := (SELECT id FROM t_ev WHERE tag='ok');
  e_nul integer := (SELECT id FROM t_ev WHERE tag='nul');
  e_fail integer := (SELECT id FROM t_ev WHERE tag='fail');
  e_gone integer := (SELECT id FROM t_ev WHERE tag='gone');
  e_live integer := (SELECT id FROM t_ev WHERE tag='live');
  h_ok integer := (SELECT id FROM t_ev WHERE tag='hok');
  h_gone integer := (SELECT id FROM t_ev WHERE tag='hgone');
BEGIN
  -- signatures / grants unchanged
  IF pg_get_function_result('public.calendar_feed_events(uuid)'::regprocedure)
     <> 'TABLE(id integer, conference_name text, start_date date, end_date date, city text, region text, event_format text, abstract_deadline date, next_early_bird_deadline date)'
    THEN RAISE EXCEPTION 'FAIL: feed result columns changed'; END IF;
  IF NOT has_function_privilege('anon','public.calendar_feed_events(uuid)','EXECUTE')
     OR has_function_privilege('anon','public.my_attendable_events(integer)','EXECUTE')
     OR has_function_privilege('anon','public.course_sessions_attendable(integer)','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.my_attendable_events(integer)','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.course_sessions_attendable(integer)','EXECUTE')
    THEN RAISE EXCEPTION 'FAIL: grants changed'; END IF;

  PERFORM set_config('request.jwt.claims', json_build_object('sub', u, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', u::text, true);
  SET LOCAL ROLE authenticated;
  tok := public.calendar_feed_token();
  SELECT array_agg(e.id ORDER BY e.id) INTO att FROM public.my_attendable_events(365) e WHERE e.id IN (SELECT id FROM t_ev);
  SELECT count(*) INTO n_ok   FROM public.course_sessions_attendable(h_ok);
  SELECT count(*) INTO n_gone FROM public.course_sessions_attendable(h_gone);
  RESET ROLE;

  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  SET LOCAL ROLE anon;
  SELECT array_agg(f.id ORDER BY f.id) INTO ids FROM public.calendar_feed_events(tok) f WHERE f.id IN (SELECT id FROM t_ev);
  RESET ROLE;

  -- feed: ok / NULL / failed archived + the live error_page row (live rows are unaffected); never the gone archived one
  IF ids IS DISTINCT FROM (SELECT array_agg(x ORDER BY x) FROM unnest(ARRAY[e_ok, e_nul, e_fail, e_live, h_ok]) x)
    THEN RAISE EXCEPTION 'FEED FAIL: got % ', ids; END IF;
  IF e_gone = ANY(ids) OR h_gone = ANY(ids) THEN RAISE EXCEPTION 'FEED FAIL: an error_page archive is in the feed'; END IF;
  -- attendable: same set
  IF att IS DISTINCT FROM (SELECT array_agg(x ORDER BY x) FROM unnest(ARRAY[e_ok, e_nul, e_fail, e_live, h_ok]) x)
    THEN RAISE EXCEPTION 'ATTEND FAIL: got % ', att; END IF;
  -- course sessions
  IF n_ok <> 1 THEN RAISE EXCEPTION 'SESS FAIL: archived hub with outcome ok returned % sessions (expected 1)', n_ok; END IF;
  IF n_gone <> 0 THEN RAISE EXCEPTION 'SESS FAIL: archived hub with error_page returned % sessions (expected 0)', n_gone; END IF;
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;

-- GENERATED from 20261213000001_cpd_attendable_and_feed_exists.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes (migration text below is byte-identical to the file).
-- Prerequisite: 20261213000000_cpd_log_calendar_feed.sql is applied (calendar_feed_tokens + the token functions).
-- Run as a role that can read every table and write auth.users (the applier / postgres).
-- Fixtures: THREE temporary auth users, one throwaway scraper source ('dryrun://d2/source') and throwaway conferences
-- ('dryrun://d2/...' source_url), one pricing tier and saves, all inserted INSIDE this transaction and rolled back with
-- it. No existing row is read for assertions or changed.
-- Covers: structure (SECURITY DEFINER + search_path public, pg_temp, STABLE, exact output columns, body reads no
-- fee / tier / currency / email / profile column, grants: my_attendable_events authenticated only -- not anon, not
-- PUBLIC; calendar_feed_token_exists anon + authenticated, not PUBLIC), my_attendable_events: user A sees only A's
-- saved events INCLUDING an archived one, ordered latest end first, future / on-demand / undated excluded, p_days
-- window (365 default, NULL = 365, clamp 0..730), exact snapshot values incl. the society code and archived flag;
-- user B sees none of A's; 500-row cap keeps the newest; NULL auth.uid() refused; anon cannot EXECUTE.
-- calendar_feed_token_exists: true for a current token (anon + authenticated), false for unknown / NULL / a reset
-- token, writes nothing (last_used_at unchanged); the live-only read policy on conferences is still in place.

BEGIN;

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

-- ===== fixtures: three temporary auth users, one throwaway source and throwaway events inside this transaction =====
CREATE TEMP TABLE t_u (tag text PRIMARY KEY, id uuid);
INSERT INTO t_u VALUES ('a', gen_random_uuid()), ('b', gen_random_uuid()), ('c', gen_random_uuid());
INSERT INTO auth.users (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u;
INSERT INTO public.user_profiles (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.scraper_sources (source_name, base_url, extraction_instructions, active, society)
VALUES ('DRYRUN D2 source', 'dryrun://d2/source', 'dry run only', false, 'DRYRUNSOC');

CREATE TEMP TABLE t_ev (tag text PRIMARY KEY, id integer);
INSERT INTO public.conferences
  (conference_name, source_url, source_id, start_date, end_date, venue_name, city, country, event_format, event_type,
   specialty, cpd_points, organiser_name, is_on_demand, archived) VALUES
  ('DRYRUN D2 p1 past live',    'dryrun://d2/p1', (SELECT id FROM public.scraper_sources WHERE base_url = 'dryrun://d2/source'),
                                                   current_date - 10, current_date - 9,   'ExCeL', 'London', 'United Kingdom', 'in_person', 'conference',
   'Cardiology', 6, 'Dry Run Society', false, false),
  ('DRYRUN D2 p2 past archived','dryrun://d2/p2', NULL, current_date - 30, current_date - 29, NULL, 'York', 'United Kingdom', 'in_person', 'course',
   NULL, NULL, NULL, false, true),
  ('DRYRUN D2 p3 future',       'dryrun://d2/p3', NULL, current_date + 10, current_date + 11, NULL, 'Leeds', NULL, 'in_person', 'conference',
   NULL, NULL, NULL, false, false),
  ('DRYRUN D2 p4 on demand',    'dryrun://d2/p4', NULL, current_date - 5,  NULL,              NULL, NULL, NULL, 'online', 'conference',
   NULL, NULL, NULL, true, false),
  ('DRYRUN D2 p5 400 days',     'dryrun://d2/p5', NULL, current_date - 401, current_date - 400, NULL, 'Bath', NULL, 'in_person', 'workshop',
   NULL, NULL, NULL, false, true),
  ('DRYRUN D2 p6 running',      'dryrun://d2/p6', NULL, current_date - 1,  current_date + 1,  NULL, 'Hull', NULL, 'hybrid', 'conference',
   NULL, NULL, NULL, false, false),
  ('DRYRUN D2 p7 undated',      'dryrun://d2/p7', NULL, NULL,              NULL,              NULL, NULL, NULL, 'online', 'conference',
   NULL, NULL, NULL, false, false),
  ('DRYRUN D2 p8 800 days',     'dryrun://d2/p8', NULL, current_date - 801, current_date - 800, NULL, 'Ely', NULL, 'in_person', 'conference',
   NULL, NULL, NULL, false, true),
  ('DRYRUN D2 pb b only',       'dryrun://d2/pb', NULL, current_date - 3,  current_date - 2,  NULL, 'Hove', NULL, 'in_person', 'conference',
   NULL, NULL, NULL, false, true);
INSERT INTO t_ev SELECT substr(source_url, 13), id FROM public.conferences WHERE source_url LIKE 'dryrun://d2/p%';
-- a fee on p1, to prove no price ever leaves the function
INSERT INTO public.pricing_tiers (conference_id, tier_label, price_gbp, currency, is_early_bird, early_bird_deadline)
SELECT (SELECT id FROM t_ev WHERE tag='p1'), 'Standard', 450, 'GBP', false, NULL;
INSERT INTO public.saved_conferences (user_id, conference_id)
SELECT (SELECT id FROM t_u WHERE tag='a'), id FROM t_ev WHERE tag IN ('p1','p2','p3','p4','p5','p6','p7','p8')
UNION ALL SELECT (SELECT id FROM t_u WHERE tag='b'), id FROM t_ev WHERE tag IN ('pb','p1');
-- user C: 505 started, archived saves -> the 500-row cap
INSERT INTO public.conferences (conference_name, source_url, start_date, end_date, event_format, event_type, archived)
SELECT 'DRYRUN D2 cap ' || g, 'dryrun://d2/cap/' || g, current_date - 20 - g, current_date - 20 - g, 'in_person', 'conference', true
  FROM generate_series(1, 505) g;
INSERT INTO public.saved_conferences (user_id, conference_id)
SELECT (SELECT id FROM t_u WHERE tag='c'), id FROM public.conferences WHERE source_url LIKE 'dryrun://d2/cap/%';

-- ===== structure: definer, search_path, volatility, output columns, grants =====
DO $$
BEGIN
  IF NOT (SELECT bool_and(prosecdef AND proconfig::text LIKE '%search_path=public, pg_temp%') FROM pg_proc
           WHERE oid IN ('public.my_attendable_events(integer)'::regprocedure, 'public.calendar_feed_token_exists(uuid)'::regprocedure))
    THEN RAISE EXCEPTION 'FUNC FAIL: not SECURITY DEFINER with search_path public, pg_temp'; END IF;
  IF (SELECT provolatile FROM pg_proc WHERE oid='public.my_attendable_events(integer)'::regprocedure) <> 's'
     OR (SELECT provolatile FROM pg_proc WHERE oid='public.calendar_feed_token_exists(uuid)'::regprocedure) <> 's'
    THEN RAISE EXCEPTION 'FUNC FAIL: functions not STABLE'; END IF;
  IF (SELECT array_agg(n ORDER BY i) FROM pg_proc p, unnest(p.proargnames, p.proargmodes) WITH ORDINALITY AS u(n, m, i)
       WHERE p.oid='public.my_attendable_events(integer)'::regprocedure AND m = 't')
     <> ARRAY['id','conference_name','start_date','end_date','venue_name','city','country','event_format','event_type',
              'specialty','cpd_points','organiser_name','society','archived']
    THEN RAISE EXCEPTION 'ATTEND FAIL: output columns differ from the contract'; END IF;
  IF (SELECT prosrc FROM pg_proc WHERE oid='public.my_attendable_events(integer)'::regprocedure)
       ~* '(price_gbp|tier_label|currency|pricing_tiers|early_bird|email|user_profiles)'
    THEN RAISE EXCEPTION 'ATTEND FAIL: function body reads a fee / tier / currency / email / profile column'; END IF;
  IF (SELECT prorettype FROM pg_proc WHERE oid='public.calendar_feed_token_exists(uuid)'::regprocedure) <> 'boolean'::regtype
     OR (SELECT proretset FROM pg_proc WHERE oid='public.calendar_feed_token_exists(uuid)'::regprocedure)
    THEN RAISE EXCEPTION 'TOKEN FAIL: calendar_feed_token_exists must return one boolean'; END IF;
  IF has_function_privilege('anon','public.my_attendable_events(integer)','EXECUTE')
     OR has_function_privilege('public','public.my_attendable_events(integer)','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.my_attendable_events(integer)','EXECUTE')
     OR NOT has_function_privilege('anon','public.calendar_feed_token_exists(uuid)','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.calendar_feed_token_exists(uuid)','EXECUTE')
     OR has_function_privilege('public','public.calendar_feed_token_exists(uuid)','EXECUTE')
    THEN RAISE EXCEPTION 'GRANT FAIL: function privileges'; END IF;
END $$;

-- ===== user A: own saved events incl. archived; started only; no on-demand / undated; window + clamp =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  v_p1 integer := (SELECT id FROM t_ev WHERE tag='p1');   -- temp tables are read before the role switch
  ids integer[]; ids730 integer[]; ids_big integer[]; ids_null integer[]; ids_neg integer[];
  r record;
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;
  SELECT array_agg(id ORDER BY ord) INTO ids FROM public.my_attendable_events() WITH ORDINALITY AS x(id, conference_name, start_date, end_date,
         venue_name, city, country, event_format, event_type, specialty, cpd_points, organiser_name, society, archived, ord);
  SELECT array_agg(e.id) INTO ids730  FROM public.my_attendable_events(730) e;
  SELECT array_agg(e.id) INTO ids_big FROM public.my_attendable_events(100000) e;
  SELECT array_agg(e.id) INTO ids_null FROM public.my_attendable_events(NULL) e;
  SELECT array_agg(e.id) INTO ids_neg FROM public.my_attendable_events(-5) e;
  SELECT * INTO r FROM public.my_attendable_events() e WHERE e.id = v_p1;
  RESET ROLE;

  -- default 365 days: running p6 (ends tomorrow), p1 (ended 9 days ago), archived p2 (29 days ago) -- in that order
  IF ids IS DISTINCT FROM ARRAY[(SELECT id FROM t_ev WHERE tag='p6'), (SELECT id FROM t_ev WHERE tag='p1'), (SELECT id FROM t_ev WHERE tag='p2')]
    THEN RAISE EXCEPTION 'ATTEND FAIL: A default rows/order %', ids; END IF;
  IF (SELECT id FROM t_ev WHERE tag='p3') = ANY(ids) THEN RAISE EXCEPTION 'ATTEND FAIL: future event returned'; END IF;
  IF (SELECT id FROM t_ev WHERE tag='p4') = ANY(ids) THEN RAISE EXCEPTION 'ATTEND FAIL: on-demand event returned'; END IF;
  IF (SELECT id FROM t_ev WHERE tag='p7') = ANY(ids) THEN RAISE EXCEPTION 'ATTEND FAIL: undated event returned'; END IF;
  IF (SELECT id FROM t_ev WHERE tag='pb') = ANY(ids) THEN RAISE EXCEPTION 'ATTEND FAIL: B''s saved event returned to A'; END IF;
  -- 730 days adds p5 (400 days), never p8 (800 days); larger values clamp to 730; NULL = 365; negative = 0
  IF NOT ((SELECT id FROM t_ev WHERE tag='p5') = ANY(ids730)) OR (SELECT id FROM t_ev WHERE tag='p8') = ANY(ids730)
    THEN RAISE EXCEPTION 'ATTEND FAIL: 730-day window %', ids730; END IF;
  IF (SELECT array_agg(x ORDER BY x) FROM unnest(ids_big) x) IS DISTINCT FROM (SELECT array_agg(x ORDER BY x) FROM unnest(ids730) x)
    THEN RAISE EXCEPTION 'ATTEND FAIL: p_days not clamped to 730'; END IF;
  IF (SELECT array_agg(x ORDER BY x) FROM unnest(ids_null) x) IS DISTINCT FROM (SELECT array_agg(x ORDER BY x) FROM unnest(ids) x)
    THEN RAISE EXCEPTION 'ATTEND FAIL: NULL p_days is not the 365 default'; END IF;
  IF ids_neg IS DISTINCT FROM ARRAY[(SELECT id FROM t_ev WHERE tag='p6')]
    THEN RAISE EXCEPTION 'ATTEND FAIL: negative p_days not clamped to 0 (%)', ids_neg; END IF;
  -- the snapshot columns of p1, incl. the society code from scraper_sources and the archived flag
  IF r.conference_name <> 'DRYRUN D2 p1 past live' OR r.venue_name <> 'ExCeL' OR r.city <> 'London' OR r.country <> 'United Kingdom'
     OR r.event_format <> 'in_person' OR r.event_type <> 'conference' OR r.specialty <> 'Cardiology' OR r.cpd_points <> 6
     OR r.organiser_name <> 'Dry Run Society' OR r.society <> 'DRYRUNSOC' OR r.archived IS DISTINCT FROM FALSE
     OR r.start_date <> current_date - 10 OR r.end_date <> current_date - 9
    THEN RAISE EXCEPTION 'ATTEND FAIL: p1 snapshot columns %', r; END IF;
END $$;

DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  v_p2 integer := (SELECT id FROM t_ev WHERE tag='p2');
  v_arch boolean;
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;
  SELECT e.archived INTO v_arch FROM public.my_attendable_events() e WHERE e.id = v_p2;
  RESET ROLE;
  IF v_arch IS DISTINCT FROM TRUE THEN RAISE EXCEPTION 'ATTEND FAIL: archived p2 not flagged archived'; END IF;
END $$;

-- ===== user B: only B's own saves; none of A's =====
DO $$
DECLARE
  b uuid := (SELECT id FROM t_u WHERE tag='b');
  ids integer[];
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', b, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', b::text, true);
  SET LOCAL ROLE authenticated;
  SELECT array_agg(e.id ORDER BY e.id) INTO ids FROM public.my_attendable_events(730) e;
  RESET ROLE;
  IF ids IS DISTINCT FROM (SELECT array_agg(id ORDER BY id) FROM t_ev WHERE tag IN ('pb','p1'))
    THEN RAISE EXCEPTION 'ATTEND FAIL: B rows %', ids; END IF;
  IF EXISTS (SELECT 1 FROM t_ev WHERE tag IN ('p2','p5','p6') AND id = ANY(ids))
    THEN RAISE EXCEPTION 'ATTEND FAIL: B sees A''s saved events'; END IF;
END $$;

-- ===== user C: 500-row cap, newest first =====
DO $$
DECLARE
  c uuid := (SELECT id FROM t_u WHERE tag='c');
  n int; oldest date;
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', c, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', c::text, true);
  SET LOCAL ROLE authenticated;
  SELECT count(*), min(e.end_date) INTO n, oldest FROM public.my_attendable_events(730) e;
  RESET ROLE;
  IF n <> 500 THEN RAISE EXCEPTION 'ATTEND FAIL: cap returned % rows', n; END IF;
  IF oldest <> current_date - 520 THEN RAISE EXCEPTION 'ATTEND FAIL: cap kept the wrong rows (oldest %)', oldest; END IF;
END $$;

-- ===== no user id / anon =====
DO $$
DECLARE caught boolean; n int;
BEGIN
  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  caught := FALSE;
  SET LOCAL ROLE authenticated;
  BEGIN SELECT count(*) INTO n FROM public.my_attendable_events(); EXCEPTION WHEN OTHERS THEN caught := SQLERRM LIKE '%Sign in required%'; END;
  RESET ROLE;
  IF NOT caught THEN RAISE EXCEPTION 'ATTEND FAIL: NULL auth.uid() not refused'; END IF;
  caught := FALSE;
  SET LOCAL ROLE anon;
  BEGIN SELECT count(*) INTO n FROM public.my_attendable_events(); EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  RESET ROLE;
  IF NOT caught THEN RAISE EXCEPTION 'ATTEND FAIL: anon could EXECUTE my_attendable_events'; END IF;
END $$;

-- ===== calendar_feed_token_exists: true for a current token, false for unknown / NULL / a reset token; anon may call =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  tok_old uuid; tok_new uuid;
  v_known boolean; v_unknown boolean; v_null boolean; v_old boolean; v_new boolean; v_auth boolean;
  last_before timestamptz; last_after timestamptz;
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;
  tok_old := public.calendar_feed_token();
  v_auth := public.calendar_feed_token_exists(tok_old);
  RESET ROLE;
  SELECT last_used_at INTO last_before FROM public.calendar_feed_tokens WHERE user_id = a;

  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  SET LOCAL ROLE anon;
  v_known   := public.calendar_feed_token_exists(tok_old);
  v_unknown := public.calendar_feed_token_exists(gen_random_uuid());
  v_null    := public.calendar_feed_token_exists(NULL);
  RESET ROLE;
  SELECT last_used_at INTO last_after FROM public.calendar_feed_tokens WHERE user_id = a;

  IF v_auth IS DISTINCT FROM TRUE OR v_known IS DISTINCT FROM TRUE THEN RAISE EXCEPTION 'TOKEN FAIL: a current token reads false'; END IF;
  IF v_unknown IS DISTINCT FROM FALSE THEN RAISE EXCEPTION 'TOKEN FAIL: an unknown token reads true'; END IF;
  IF v_null IS DISTINCT FROM FALSE THEN RAISE EXCEPTION 'TOKEN FAIL: NULL token is not false'; END IF;
  IF last_after IS DISTINCT FROM last_before THEN RAISE EXCEPTION 'TOKEN FAIL: the existence check wrote last_used_at'; END IF;

  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;
  tok_new := public.reset_calendar_feed_token();
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  SET LOCAL ROLE anon;
  v_old := public.calendar_feed_token_exists(tok_old);
  v_new := public.calendar_feed_token_exists(tok_new);
  RESET ROLE;
  IF v_old IS DISTINCT FROM FALSE THEN RAISE EXCEPTION 'TOKEN FAIL: a reset token still reads true'; END IF;
  IF v_new IS DISTINCT FROM TRUE THEN RAISE EXCEPTION 'TOKEN FAIL: the new token reads false'; END IF;
END $$;

-- ===== nothing else changed: existing RLS on conferences untouched by this migration =====
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='conferences' AND coalesce(qual,'') LIKE '%archived = false%')
    THEN RAISE EXCEPTION 'RLS FAIL: the live-only read policy on conferences is missing'; END IF;
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;

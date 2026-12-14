-- GENERATED from 20261213000007_cpd_gone_after_end.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes (migration text below is byte-identical to the file).
-- Prerequisites: 20261213000000 .. 20261213000005 applied (and conferences.last_detail_outcome / last_detail_attempt_at
-- from the Brief F migration). Run as a role that can write auth.users and own the functions (the applier / postgres).
-- Saves are inserted by that role, so the saved_at trigger keeps the back-dated saved_at values.
-- Fixtures: ONE temporary auth user, 'dryrun://d3t2h/...' conferences (saved 100 days ago, i.e. while live) + course
-- session history rows for the hubs, rolled back with the transaction. gone_on is set on the fixtures the way the
-- scraper's read bookkeeping does (first error_page read; an ok read clears it). Asserts (calendar_feed_events as anon via
-- the token, my_attendable_events and course_sessions_attendable as the user), D3-FX2 rules:
--   column gone_on exists (date, nullable); backfill left no error_page row with a read time and no gone_on;
--   backfill = LEAST(London date of the read, London date of the last ok read + 1) (23:30 UTC on a summer day = the NEXT
--   London day; a last ok read 50 days ago and a gone read 5 days ago = 49 days ago);
--   public.cpd_gone_date: gone_on / derived / -infinity / NULL, EXECUTE revoked from anon + authenticated;
--   H3 boundary (event -44 .. -40): gone the day before the start -> OUT; on the start day, mid-event, on the end day,
--     after the end -> IN; (event -41 .. -40) gone -45 / re-read later -> OUT; gone on the end day -> IN (was OUT);
--   safety net (error_page, no gone_on): no read time -> OUT; read after the end, no ok read -> IN (was OUT); read after
--     the end with an ok read before the start -> OUT; ok read cleared gone_on -> IN; outcome ok -> IN; live -> IN;
--   M1 hubs (per session): gone after its end -> 1 session; gone before every session -> 0; gone between two sessions
--     (stored dates after it) -> the earlier session only (row OUT of feed / prompts); gone while sessions were still
--     ahead (stored end in the future) -> the earlier session only; D3-FX3 (LOW): a session starting ON the day the page
--     went away counts (hsame: 1 session, row IN - the event rule's "gone on the start day = attended");
-- plus signatures and grants unchanged.

BEGIN;

-- ============================================================
-- D3-T2 (B) + D3-FX CPD -- 2026-12-13. Owner (2026-12-13): "An event whose page went away (or was marked gone) after it
-- ended still counts as attended and stays in the calendar feed for its 12 months. Only an event cancelled before its
-- date drops out." 20261213000005 excluded EVERY archived row with last_detail_outcome = 'error_page'.
--   1. public.conferences.gone_on date NULL: the Europe/London date of the FIRST error_page read (404 / 410, or a
--      cancelled <title> / first <h1>). Written only by the scraper's read bookkeeping (database.mark_detail_read,
--      service role): set once while NULL, cleared by an 'ok' read, untouched by failed / blocked reads. A DURABLE
--      date is needed because the scraper re-reads archived rows (--recheck-all re-reads rows archived in the last
--      90 days; an archived row back on a listing is re-detailed): a 404 re-read after the end date moves
--      last_detail_attempt_at past the end, so last_detail_attempt_at cannot say WHEN the page went away.
--      Backfill (D3-FX2): rows whose last read was error_page get the EARLIEST date the page can have gone away:
--      LEAST(London date of that read, London date of the last ok read (last_detail_at) + 1) - the first gone read
--      happened after the last ok read, and the earlier bound never lets an event cancelled before its date come back
--      as attended (about 39 rows on 2026-12-13; this UPDATE fires the conferences row triggers for those rows only).
--   2. public.cpd_gone_date(gone_on, last_detail_outcome, last_detail_attempt_at, last_detail_at) -> date (D3-FX2):
--      the date the event's page went away - gone_on; else, for an error_page row with no gone_on, the backfill
--      expression (safety net); '-infinity' when an error_page row has no date at all (always "before"); NULL for a row
--      whose page did not go away. Scalar arguments (never a computed column of conferences); EXECUTE revoked from
--      PUBLIC / anon / authenticated - only the SECURITY DEFINER functions below (run as their owner) call it.
--   3. CREATE OR REPLACE of calendar_feed_events(uuid), my_attendable_events(integer), course_sessions_attendable(integer):
--      same signatures, columns, grants and caps; the change from 20261213000005 is the ARCHIVED branch of each.
--      D3-FX2 (H3): "cancelled before its date" = gone BEFORE THE START. An archived row is excluded only when
--          cpd_gone_date(...) < COALESCE(start_date, end_date)
--      gone on the start day, mid-event, on the end day or after it = attended (kept). Live rows are unchanged.
--      calendar_feed_events / my_attendable_events return the row with its OWN stored dates (for a course hub: the one
--      session those dates are), so the start boundary judges that session; they read no session table.
--      D3-FX2 (M1): course_sessions_attendable judges a course hub PER SESSION: a session that started no later than the
--      day the page went away is attendable even if the hub page went away later (also when the hub's stored end is
--      still ahead: saved no later than the day it went away); a session starting after that date is not; the
--      hub-level gone test no longer hides earlier sessions. D3-FX3 (LOW): a session starting ON the gone day counts
--      (start_date <= gone), the same boundary as an event gone on its start day.
-- No policy or grant change on existing objects (authenticated reads conferences through the existing table grant +
-- RLS). Idempotent. No BEGIN/COMMIT (the applier wraps). Rollback: 20261213000007_cpd_gone_after_end_rollback.sql (the
-- 000005 bodies + DROP FUNCTION cpd_gone_date + DROP COLUMN gone_on). Dry run: dry_run_20261213h_cpd.sql.
-- Apply: cd medconf-scraper && ./.venv/bin/python apply_migration.py ../supabase/migrations/20261213000007_cpd_gone_after_end.sql
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- 0. conferences.gone_on + backfill
ALTER TABLE public.conferences ADD COLUMN IF NOT EXISTS gone_on date NULL;

COMMENT ON COLUMN public.conferences.gone_on IS
  'Europe/London date of the FIRST error_page read of the event''s own page (404 / 410 or a cancelled title / first h1). '
  'Set once by the scraper''s read bookkeeping (service role), cleared by an ok read. The CPD functions exclude an archived '
  'row only when it went away before its start (public.cpd_gone_date < COALESCE(start_date, end_date)). Migration '
  '20261213000007.';

UPDATE public.conferences
   SET gone_on = LEAST((last_detail_attempt_at AT TIME ZONE 'Europe/London')::date,
                       (last_detail_at AT TIME ZONE 'Europe/London')::date + 1)
 WHERE last_detail_outcome = 'error_page'
   AND gone_on IS NULL;

-- 0b. the date the page went away (D3-FX2)
CREATE OR REPLACE FUNCTION public.cpd_gone_date(p_gone_on date, p_outcome text, p_attempt timestamptz,
                                                p_last_ok timestamptz)
RETURNS date
LANGUAGE sql
STABLE
SET search_path = public, pg_temp
AS $$
  SELECT CASE
           WHEN p_gone_on IS NOT NULL THEN p_gone_on
           WHEN p_outcome IS NOT DISTINCT FROM 'error_page'
             THEN COALESCE(LEAST((p_attempt AT TIME ZONE 'Europe/London')::date,
                                 (p_last_ok AT TIME ZONE 'Europe/London')::date + 1),
                           '-infinity'::date)
         END
$$;

COMMENT ON FUNCTION public.cpd_gone_date(date, text, timestamptz, timestamptz) IS
  'D3-FX2: the date an event''s own page went away - gone_on; else, for an error_page row with no gone_on, '
  'LEAST(London date of the last read, London date of the last ok read + 1); -infinity when no date is known; NULL when '
  'the page did not go away. Called only by the CPD SECURITY DEFINER functions. Migration 20261213000007.';

REVOKE ALL ON FUNCTION public.cpd_gone_date(date, text, timestamptz, timestamptz) FROM PUBLIC, anon, authenticated;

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
            -- 20261213000007 (D3-FX2): excluded only when the page went away BEFORE the event's start (gone on the
            -- start day, mid-event or after the end = attended); error_page with no date = excluded (safety net)
            AND NOT COALESCE(public.cpd_gone_date(c.gone_on, c.last_detail_outcome, c.last_detail_attempt_at,
                                                  c.last_detail_at) < COALESCE(c.start_date, c.end_date), FALSE)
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
              -- 20261213000007 (D3-FX2): excluded only when the page went away BEFORE the event's start (gone on
              -- the start day, mid-event or after the end = attended); error_page with no date = excluded (safety net)
              AND NOT COALESCE(public.cpd_gone_date(c.gone_on, c.last_detail_outcome, c.last_detail_attempt_at,
                                                    c.last_detail_at) < COALESCE(c.start_date, c.end_date), FALSE)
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
  v_uid  uuid := auth.uid();
  v_gone date;
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Sign in required' USING ERRCODE = '42501';
  END IF;
  IF p_conference_id IS NULL THEN
    RETURN;
  END IF;

  -- D3-FX2 (M1): an ARCHIVED hub is judged per session against the date its page went away (NULL = it did not)
  SELECT CASE WHEN c.archived IS TRUE
              THEN public.cpd_gone_date(c.gone_on, c.last_detail_outcome, c.last_detail_attempt_at, c.last_detail_at)
         END
    INTO v_gone
    FROM public.conferences c
   WHERE c.id = p_conference_id;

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
                          AND sc.saved_at IS NOT NULL
                          AND ((COALESCE(c.end_date, c.start_date) < current_date
                                AND sc.saved_at::date <= COALESCE(c.end_date, c.start_date) + 1)
                               -- D3-FX2 (M1): a hub whose page went away while sessions were still ahead: saved no
                               -- later than the day it went away (its earlier sessions stay attendable)
                               OR (v_gone IS NOT NULL AND v_gone > '-infinity'::date
                                   AND sc.saved_at::date <= v_gone))))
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
       AND (v_gone IS NULL OR h.start_date <= v_gone)      -- D3-FX2 (M1) / D3-FX3: started no later than the day the
                                                           -- page went away (same rule as the event: gone on the start day = attended)
    UNION ALL
    SELECT cs.id::text, cs.start_date::date, cs.end_date::date, cs.start_time::text,
           cs.venue_name::text, cs.city::text, cs.region::text, cs.country::text, 1, NULL::timestamptz
      FROM public.course_sessions cs
     WHERE cs.course_id = p_conference_id
       AND cs.start_date <= current_date
       AND cs.start_date >= current_date - 365
       AND (v_gone IS NULL OR cs.start_date <= v_gone)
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

-- schema + backfill checks (before the fixtures exist)
DO $$
DECLARE n_left int; n_set int;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                  WHERE table_schema = 'public' AND table_name = 'conferences' AND column_name = 'gone_on'
                    AND data_type = 'date' AND is_nullable = 'YES')
    THEN RAISE EXCEPTION 'FAIL: conferences.gone_on missing or not a nullable date'; END IF;
  SELECT count(*) INTO n_left FROM public.conferences
   WHERE last_detail_outcome = 'error_page' AND last_detail_attempt_at IS NOT NULL AND gone_on IS NULL;
  IF n_left <> 0 THEN RAISE EXCEPTION 'FAIL: % error_page rows with a read time have no gone_on after the backfill', n_left; END IF;
  SELECT count(*) INTO n_set FROM public.conferences WHERE gone_on IS NOT NULL;
  RAISE NOTICE 'D3FX2 backfill: % rows carry gone_on', n_set;
END $$;

CREATE TEMP TABLE t_ev (tag text PRIMARY KEY, id integer);
-- tag, start, end, archived, outcome, read time, last ok read, gone_on, type, expected IN feed / prompts, hub sessions
CREATE TEMP TABLE t_fx (tag text PRIMARY KEY, sd date, ed date, arch boolean, oc text, att timestamptz, lok timestamptz,
                        gone date, typ text, want_in boolean, want_sess integer);
INSERT INTO t_fx VALUES
  ('after',   current_date - 41, current_date - 40, true,  'error_page', ((current_date - 10)::timestamp + interval '3 hours') AT TIME ZONE 'Europe/London', NULL, current_date - 10, 'conference', true,  NULL),
  ('onday',   current_date - 41, current_date - 40, true,  'error_page', ((current_date - 40)::timestamp + interval '23 hours') AT TIME ZONE 'Europe/London', NULL, current_date - 40, 'conference', true,  NULL),
  ('before',  current_date - 41, current_date - 40, true,  'error_page', ((current_date - 45)::timestamp + interval '3 hours') AT TIME ZONE 'Europe/London', NULL, current_date - 45, 'conference', false, NULL),
  ('reread',  current_date - 41, current_date - 40, true,  'error_page', ((current_date - 5)::timestamp + interval '3 hours') AT TIME ZONE 'Europe/London', NULL, current_date - 45, 'conference', false, NULL),
  ('notime',  current_date - 41, current_date - 40, true,  'error_page', NULL, NULL, NULL, 'conference', false, NULL),
  ('nodate',  current_date - 41, current_date - 40, true,  'error_page', ((current_date - 10)::timestamp) AT TIME ZONE 'Europe/London', NULL, NULL, 'conference', true, NULL),
  ('nodatelo',current_date - 41, current_date - 40, true,  'error_page', ((current_date - 10)::timestamp) AT TIME ZONE 'Europe/London', ((current_date - 50)::timestamp + interval '12 hours') AT TIME ZONE 'Europe/London', NULL, 'conference', false, NULL),
  ('back',    current_date - 41, current_date - 40, true,  'error_page', ((current_date - 45)::timestamp) AT TIME ZONE 'Europe/London', NULL, current_date - 45, 'conference', true,  NULL),
  ('ok',      current_date - 41, current_date - 40, true,  'ok',         ((current_date - 45)::timestamp) AT TIME ZONE 'Europe/London', NULL, NULL, 'conference', true,  NULL),
  ('live',    current_date - 11, current_date - 10, false, 'error_page', ((current_date - 20)::timestamp) AT TIME ZONE 'Europe/London', NULL, current_date - 20, 'conference', true,  NULL),
  ('bm1',     current_date - 44, current_date - 40, true,  'error_page', ((current_date - 30)::timestamp) AT TIME ZONE 'Europe/London', NULL, current_date - 45, 'conference', false, NULL),
  ('bstart',  current_date - 44, current_date - 40, true,  'error_page', ((current_date - 30)::timestamp) AT TIME ZONE 'Europe/London', NULL, current_date - 44, 'conference', true,  NULL),
  ('bmid',    current_date - 44, current_date - 40, true,  'error_page', ((current_date - 30)::timestamp) AT TIME ZONE 'Europe/London', NULL, current_date - 42, 'conference', true,  NULL),
  ('bend',    current_date - 44, current_date - 40, true,  'error_page', ((current_date - 30)::timestamp) AT TIME ZONE 'Europe/London', NULL, current_date - 40, 'conference', true,  NULL),
  ('bafter',  current_date - 44, current_date - 40, true,  'error_page', ((current_date - 30)::timestamp) AT TIME ZONE 'Europe/London', NULL, current_date - 39, 'conference', true,  NULL),
  ('bflo',    current_date - 41, current_date - 40, true,  'error_page', ((current_date - 5)::timestamp + interval '3 hours') AT TIME ZONE 'Europe/London', ((current_date - 50)::timestamp + interval '12 hours') AT TIME ZONE 'Europe/London', NULL, 'conference', false, NULL),
  ('hafter',  current_date - 41, current_date - 40, true,  'error_page', ((current_date - 10)::timestamp) AT TIME ZONE 'Europe/London', NULL, current_date - 10, 'course', true,  1),
  ('hbefore', current_date - 41, current_date - 40, true,  'error_page', ((current_date - 5)::timestamp) AT TIME ZONE 'Europe/London', NULL, current_date - 45, 'course', false, 0),
  ('hsplit',  current_date - 41, current_date - 40, true,  'error_page', ((current_date - 5)::timestamp) AT TIME ZONE 'Europe/London', NULL, current_date - 50, 'course', false, 1),
  ('hmid',    current_date - 20, current_date + 30, true,  'error_page', ((current_date - 5)::timestamp) AT TIME ZONE 'Europe/London', NULL, current_date - 30, 'course', false, 1),
  ('hsame',   current_date - 41, current_date - 40, true,  'error_page', ((current_date - 5)::timestamp) AT TIME ZONE 'Europe/London', NULL, current_date - 41, 'course', true,  1),
  ('bfexpr',  current_date - 41, current_date - 40, true,  'error_page', timestamptz '2026-07-01 23:30:00+00', NULL, NULL, 'conference', false, NULL);

INSERT INTO public.conferences
  (conference_name, source_url, start_date, end_date, city, event_format, event_type, is_on_demand, archived,
   last_detail_outcome, last_detail_attempt_at, last_detail_at, gone_on)
SELECT 'DRYRUN D3T2H ' || f.tag, 'dryrun://d3t2h/' || f.tag, f.sd, f.ed, CASE WHEN f.typ = 'course' THEN NULL ELSE 'York' END,
       'in_person', f.typ, false, f.arch, f.oc, f.att, f.lok, f.gone
  FROM t_fx f;
INSERT INTO t_ev SELECT substr(source_url, 16), id FROM public.conferences WHERE source_url LIKE 'dryrun://d3t2h/%';
GRANT SELECT ON t_u TO authenticated, anon;
GRANT SELECT ON t_ev TO authenticated, anon;
GRANT SELECT ON t_fx TO authenticated, anon;

-- the scraper's ok read on 'back': outcome ok, gone_on cleared (database._mark_gone_on)
UPDATE public.conferences SET last_detail_outcome = 'ok', last_detail_attempt_at = now(), gone_on = NULL
 WHERE id = (SELECT id FROM t_ev WHERE tag = 'back');
-- the migration's backfill expression, applied to the 'bfexpr' and 'bflo' fixtures only
UPDATE public.conferences
   SET gone_on = LEAST((last_detail_attempt_at AT TIME ZONE 'Europe/London')::date,
                       (last_detail_at AT TIME ZONE 'Europe/London')::date + 1)
 WHERE last_detail_outcome = 'error_page' AND gone_on IS NULL
   AND id IN (SELECT id FROM t_ev WHERE tag IN ('bfexpr', 'bflo'));

INSERT INTO public.saved_conferences (user_id, conference_id, saved_at)
SELECT (SELECT id FROM t_u), e.id, (current_date - 100)::timestamptz FROM t_ev e WHERE e.tag <> 'bfexpr';   -- all saved while live

INSERT INTO public.course_session_history (session_id, course_id, start_date, city)
SELECT gen_random_uuid(), e.id, current_date - 41, 'Derby' FROM t_ev e WHERE e.tag IN ('hafter', 'hbefore', 'hsplit', 'hsame')
UNION ALL
SELECT gen_random_uuid(), e.id, current_date - 60, 'Derby' FROM t_ev e WHERE e.tag IN ('hsplit', 'hmid')
UNION ALL
SELECT gen_random_uuid(), e.id, current_date - 20, 'Derby' FROM t_ev e WHERE e.tag = 'hmid';

DO $$
DECLARE
  u uuid := (SELECT id FROM t_u);
  tok uuid; ids integer[]; att integer[]; expected integer[]; r record; n int; sess text := '';
  sess_counts jsonb := '{}'::jsonb;
BEGIN
  IF (SELECT count(*) FROM t_ev) <> (SELECT count(*) FROM t_fx) THEN RAISE EXCEPTION 'FAIL: fixtures missing'; END IF;
  IF (SELECT gone_on FROM public.conferences WHERE id = (SELECT id FROM t_ev WHERE tag='bfexpr')) IS DISTINCT FROM date '2026-07-02'
    THEN RAISE EXCEPTION 'FAIL: backfill expression is not the London date of the read'; END IF;
  IF (SELECT gone_on FROM public.conferences WHERE id = (SELECT id FROM t_ev WHERE tag='bflo')) IS DISTINCT FROM current_date - 49
    THEN RAISE EXCEPTION 'FAIL: backfill did not take the last ok read + 1 (earlier bound)'; END IF;
  -- the helper
  IF public.cpd_gone_date(current_date - 3, 'ok', NULL, NULL) IS DISTINCT FROM current_date - 3
     OR public.cpd_gone_date(NULL, 'error_page', timestamptz '2026-07-01 23:30:00+00', NULL) IS DISTINCT FROM date '2026-07-02'
     OR public.cpd_gone_date(NULL, 'error_page', timestamptz '2026-07-10 10:00:00+00', timestamptz '2026-07-01 10:00:00+00')
        IS DISTINCT FROM date '2026-07-02'
     OR public.cpd_gone_date(NULL, 'error_page', NULL, NULL) IS DISTINCT FROM '-infinity'::date
     OR public.cpd_gone_date(NULL, 'ok', now(), now()) IS NOT NULL
     OR public.cpd_gone_date(NULL, NULL, NULL, NULL) IS NOT NULL
    THEN RAISE EXCEPTION 'FAIL: cpd_gone_date'; END IF;
  -- signatures / grants unchanged (+ the helper is not callable by API roles)
  IF pg_get_function_result('public.calendar_feed_events(uuid)'::regprocedure)
     <> 'TABLE(id integer, conference_name text, start_date date, end_date date, city text, region text, event_format text, abstract_deadline date, next_early_bird_deadline date)'
    THEN RAISE EXCEPTION 'FAIL: feed result columns changed'; END IF;
  IF pg_get_function_result('public.my_attendable_events(integer)'::regprocedure)
     <> 'TABLE(id integer, conference_name text, start_date date, end_date date, venue_name text, city text, country text, event_format text, event_type text, specialty text, cpd_points integer, organiser_name text, society text, archived boolean)'
    THEN RAISE EXCEPTION 'FAIL: attendable result columns changed'; END IF;
  IF pg_get_function_result('public.course_sessions_attendable(integer)'::regprocedure)
     <> 'TABLE(session_key text, start_date date, end_date date, start_time text, venue_name text, city text, region text, country text)'
    THEN RAISE EXCEPTION 'FAIL: sessions result columns changed'; END IF;
  IF NOT has_function_privilege('anon','public.calendar_feed_events(uuid)','EXECUTE')
     OR has_function_privilege('anon','public.my_attendable_events(integer)','EXECUTE')
     OR has_function_privilege('anon','public.course_sessions_attendable(integer)','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.my_attendable_events(integer)','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.course_sessions_attendable(integer)','EXECUTE')
     OR has_function_privilege('anon','public.cpd_gone_date(date,text,timestamptz,timestamptz)','EXECUTE')
     OR has_function_privilege('authenticated','public.cpd_gone_date(date,text,timestamptz,timestamptz)','EXECUTE')
    THEN RAISE EXCEPTION 'FAIL: grants changed'; END IF;

  PERFORM set_config('request.jwt.claims', json_build_object('sub', u, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', u::text, true);
  SET LOCAL ROLE authenticated;
  tok := public.calendar_feed_token();
  SELECT array_agg(e.id ORDER BY e.id) INTO att FROM public.my_attendable_events(365) e WHERE e.id IN (SELECT id FROM t_ev);
  FOR r IN SELECT f.tag, e.id, f.want_sess FROM t_fx f JOIN t_ev e USING (tag) WHERE f.want_sess IS NOT NULL ORDER BY f.tag LOOP
    SELECT count(*) INTO n FROM public.course_sessions_attendable(r.id);
    sess_counts := sess_counts || jsonb_build_object(r.tag, n);
  END LOOP;
  RESET ROLE;

  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  SET LOCAL ROLE anon;
  SELECT array_agg(f.id ORDER BY f.id) INTO ids FROM public.calendar_feed_events(tok) f WHERE f.id IN (SELECT id FROM t_ev);
  RESET ROLE;

  SELECT array_agg(e.id ORDER BY e.id) INTO expected FROM t_fx f JOIN t_ev e USING (tag) WHERE f.want_in;
  IF ids IS DISTINCT FROM expected THEN
    RAISE EXCEPTION 'FEED FAIL: got % expected % (in: %)', ids, expected,
      (SELECT string_agg(e.tag, ',' ORDER BY e.tag) FROM t_ev e WHERE e.id = ANY(ids)); END IF;
  IF att IS DISTINCT FROM expected THEN
    RAISE EXCEPTION 'ATTEND FAIL: got % expected % (in: %)', att, expected,
      (SELECT string_agg(e.tag, ',' ORDER BY e.tag) FROM t_ev e WHERE e.id = ANY(att)); END IF;
  FOR r IN SELECT f.tag, f.want_sess FROM t_fx f WHERE f.want_sess IS NOT NULL ORDER BY f.tag LOOP
    IF (sess_counts ->> r.tag)::int <> r.want_sess THEN
      RAISE EXCEPTION 'SESS FAIL: hub % returned % sessions (expected %)', r.tag, sess_counts ->> r.tag, r.want_sess; END IF;
  END LOOP;

  RAISE NOTICE 'D3FX2 OK: in feed + prompts: %; out: %; hub sessions %',
    (SELECT string_agg(f.tag, ',' ORDER BY f.tag) FROM t_fx f WHERE f.want_in),
    (SELECT string_agg(f.tag, ',' ORDER BY f.tag) FROM t_fx f WHERE NOT f.want_in AND f.tag <> 'bfexpr'),
    sess_counts;
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;

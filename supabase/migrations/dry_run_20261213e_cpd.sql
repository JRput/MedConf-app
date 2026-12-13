-- GENERATED from 20261213000004_cpd_feed_history_sessions.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes (migration text below is byte-identical to the file).
-- Prerequisites: 20261213000000 .. 20261213000003 applied (cpd_entries, calendar_feed_tokens + token functions,
-- saved_conferences_server_saved_at trigger).
-- Run as a role that can read every table, write auth.users and own the new objects (the applier / postgres). Saves are
-- inserted by that role, so the saved_at trigger keeps the back-dated saved_at values the asserts rely on.
-- Fixtures: THREE temporary auth users and throwaway conferences ('dryrun://d2e/...' source_url), saves, course_sessions
-- and CPD entries, all inserted INSIDE this transaction and rolled back with it. No existing row is read for assertions
-- or changed. One throwaway trigger + function on course_session_history forces a capture failure and is dropped again.
-- Covers:
--   structure: calendar_feed_events result columns/types byte-identical, VOLATILE definer, grants anon + authenticated
--     (not PUBLIC), no fee / currency column; course_sessions_attendable exact result, STABLE definer, authenticated only;
--     course_session_history RLS on, no policies, no anon / authenticated privilege, (course_id, start_date, ...) index;
--     AFTER DELETE row trigger with a definer function no client may execute; course_sessions read policy still there;
--     both cpd_entries CHECKs present and validated.
--   feed: A gets live future + live undated + an archived event that ended 6 months ago and was saved while live, in
--     that order; never a 13-month-old archived one, an archived one saved after it ended, a live one that ended 13
--     months ago, an event archived before its end, or B's saves; B gets only B's; unknown / NULL token 0 rows;
--     last_used_at stamped.
--   CPD: 1989-12-31 and 2101-01-01 start dates and a 2101-01-01 end date refused by the named CHECKs; 1990-01-01,
--     2100-12-31 and a NULL end accepted.
--   history: deleting past sessions inserts history rows (with the full snapshot), a future one does not, the delete
--     removes every row; a re-inserted copy of a captured session adds no second row (first id kept); a forced capture
--     failure does not block the delete; deleting a course cascades without leaving history rows.
--   course_sessions_attendable: a live hub returns today's current session + the captured past ones, newest first, with
--     the history id as session_key (a current re-inserted copy is deduplicated away), never future / > 365-day sessions;
--     an archived hub returns nothing to a user who saved it after it ended or never saved it, and its captured session to
--     a user who saved it while live; non-hub / unknown / NULL id -> 0 rows; 100-row cap keeps the newest; NULL
--     auth.uid() -> 'Sign in required' (42501); anon cannot EXECUTE it nor read the history table, nor can authenticated.

BEGIN;

-- ============================================================
-- CPD follow-ups (UX Brief D2, ticket D2-T1) -- 2026-12-13. Owner decisions 2026-12-13:
--   "2. Calendar feed: keep past saved events for 12 months (not just upcoming), then drop them.
--    3. Course hubs: add "I attended" for a specific past session of a hub course (pick the session; snapshot that
--       session's date and place).
--    6. Also: add a database check for CPD dates (1990-2100) to match the website ..."
--
--   1. public.calendar_feed_events(p_token uuid): CREATE OR REPLACE, same signature, output columns, types, grants
--      (anon + authenticated), 500-row cap and last_used_at behaviour. Rows now: the token owner's saved events that are
--        - live (archived = FALSE), dated within the window or undated (undated live rows were in the feed before and
--          still are: the ICS builder lists them by abstract / early-bird date), OR
--        - archived AND ended AND saved while live (sc.saved_at::date <= COALESCE(end_date, start_date) + 1) -- the
--          my_attendable_events security rule (20261213000002; saved_at is server time since 20261213000003), so
--          saving an old / hidden event id later reveals nothing,
--      and in both cases COALESCE(end_date, start_date) >= current_date - 12 months (12-month retention; older ones drop
--      out of the feed automatically). Order unchanged (latest relevant date first), so past events are the first to
--      fall off the 500 cap. Never a fee / tier / currency / user id; never another user's row.
--   2. public.cpd_entries: CHECK start_date BETWEEN 1990-01-01 AND 2100-12-31 and end_date NULL or in the same range
--      (the website's bounds). Added NOT VALID, then VALIDATE (no existing row violates; the VALIDATE proves it).
--   3. public.course_session_history: the past sessions of course hubs. The nightly hub sync (medconf-scraper/database.py,
--      unchanged) DELETES a session once it is past, so an AFTER DELETE trigger on course_sessions copies the deleted row
--      when OLD.start_date <= current_date (the session has happened). Columns: session_id (the deleted row's id, PK),
--      course_id (-> conferences ON DELETE CASCADE), start_date, end_date, start_time, venue_name, city, region, country,
--      captured_at. One row per real session: a UNIQUE index on (course_id, start_date, COALESCE(end_date, start_date),
--      COALESCE(start_time,''), COALESCE(venue_name,''), COALESCE(city,'')) + ON CONFLICT DO NOTHING keeps the FIRST
--      capture when the scraper's replace path deletes and re-inserts the same session under a new id (its leading
--      columns serve the (course_id, start_date) lookups). Never blocks the delete: a capture error is caught, logged
--      as a WARNING (course id + SQLSTATE only) and the trigger returns OLD. A session whose course is being deleted in
--      the same statement is not captured (the history row would cascade away anyway).
--      RLS ON with NO policies; no privilege for PUBLIC / anon / authenticated; service_role only. Read solely through
--      course_sessions_attendable(). course_sessions' data, policies and grants are unchanged (trigger only).
--   4. public.course_sessions_attendable(p_conference_id integer): SECURITY DEFINER, STABLE, search_path public, pg_temp;
--      EXECUTE for authenticated only; auth.uid() NULL -> 'Sign in required' (42501). Returns <= 100 sessions of that
--      course, newest first, with start_date in [current_date - 365, current_date], from course_session_history UNION the
--      current course_sessions rows, deduplicated (by session id, then by the history table's natural key; a history row
--      wins over a current row so session_key never changes when the session is later deleted). Only when the conference
--      exists, is a course hub (has at least one session row, current or history) and is either live (archived IS NOT
--      TRUE) or archived and saved by the caller while live (the my_attendable_events rule) -- otherwise zero rows, so an
--      archived / hidden course cannot be enumerated by id. Columns: session_key text, start_date date, end_date date,
--      start_time text, venue_name text, city text, region text, country text. No fees, no user data.
-- No existing table's data, policy or grant changes. Idempotent. No BEGIN/COMMIT (the applier wraps).
-- Rollback: 20261213000004_cpd_feed_history_sessions_rollback.sql. Dry run: dry_run_20261213e_cpd.sql.
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- ------------------------------------------------------------
-- 1. calendar_feed_events: past saved events stay for 12 months
-- ------------------------------------------------------------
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
            AND sc.saved_at IS NOT NULL
            AND sc.saved_at::date <= COALESCE(c.end_date, c.start_date) + 1)
         )
   ORDER BY GREATEST(c.start_date, c.end_date, c.abstract_deadline, eb.next_early_bird_deadline) DESC NULLS LAST,
            c.id DESC
   LIMIT 500;
END $$;

REVOKE ALL ON FUNCTION public.calendar_feed_events(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.calendar_feed_events(uuid) TO anon, authenticated;

-- ------------------------------------------------------------
-- 2. cpd_entries: dates between 1990-01-01 and 2100-12-31 (the website's bounds)
-- ------------------------------------------------------------
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint
                  WHERE conrelid = 'public.cpd_entries'::regclass AND conname = 'cpd_entries_start_date_range_check') THEN
    ALTER TABLE public.cpd_entries
      ADD CONSTRAINT cpd_entries_start_date_range_check
      CHECK (start_date BETWEEN DATE '1990-01-01' AND DATE '2100-12-31') NOT VALID;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint
                  WHERE conrelid = 'public.cpd_entries'::regclass AND conname = 'cpd_entries_end_date_range_check') THEN
    ALTER TABLE public.cpd_entries
      ADD CONSTRAINT cpd_entries_end_date_range_check
      CHECK (end_date IS NULL OR end_date BETWEEN DATE '1990-01-01' AND DATE '2100-12-31') NOT VALID;
  END IF;
END $$;

-- No-ops when already validated; fails (and the whole migration rolls back) if any stored row is out of range.
ALTER TABLE public.cpd_entries VALIDATE CONSTRAINT cpd_entries_start_date_range_check;
ALTER TABLE public.cpd_entries VALIDATE CONSTRAINT cpd_entries_end_date_range_check;

-- ------------------------------------------------------------
-- 3. course_session_history + the capture trigger on course_sessions
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.course_session_history (
  session_id   uuid        PRIMARY KEY,   -- the deleted course_sessions.id (first capture of this session)
  course_id    integer     NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  start_date   date        NOT NULL,
  end_date     date,
  start_time   text,
  venue_name   text,
  city         text,
  region       text,
  country      text,
  captured_at  timestamptz NOT NULL DEFAULT now()
);

-- One row per real session (the replace path deletes and re-inserts the same session under a new id); the leading
-- (course_id, start_date) columns also serve the per-course lookups and the ON DELETE CASCADE from conferences.
CREATE UNIQUE INDEX IF NOT EXISTS course_session_history_natural_key
  ON public.course_session_history (course_id, start_date, (COALESCE(end_date, start_date)),
                                    (COALESCE(start_time, '')), (COALESCE(venue_name, '')), (COALESCE(city, '')));

ALTER TABLE public.course_session_history ENABLE ROW LEVEL SECURITY;
-- No policies: service role and the definer functions below only.
REVOKE ALL ON TABLE public.course_session_history FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.course_session_history TO service_role;

CREATE OR REPLACE FUNCTION public.course_sessions_capture_history()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
  IF OLD.start_date IS NOT NULL AND OLD.start_date <= current_date THEN
    BEGIN
      INSERT INTO public.course_session_history
             (session_id, course_id, start_date, end_date, start_time, venue_name, city, region, country)
      SELECT OLD.id, OLD.course_id, OLD.start_date, OLD.end_date, OLD.start_time::text, OLD.venue_name::text,
             OLD.city::text, OLD.region::text, OLD.country::text
       WHERE EXISTS (SELECT 1 FROM public.conferences c WHERE c.id = OLD.course_id)   -- course not being deleted
      ON CONFLICT DO NOTHING;
    EXCEPTION WHEN OTHERS THEN
      -- never block the delete; no row content in the message
      RAISE WARNING 'course_session_history: capture skipped for a session of course % (SQLSTATE %)', OLD.course_id, SQLSTATE;
    END;
  END IF;
  RETURN OLD;
END $$;

REVOKE ALL ON FUNCTION public.course_sessions_capture_history() FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS course_sessions_capture_history ON public.course_sessions;
CREATE TRIGGER course_sessions_capture_history
  AFTER DELETE ON public.course_sessions
  FOR EACH ROW EXECUTE FUNCTION public.course_sessions_capture_history();

-- ------------------------------------------------------------
-- 4. course_sessions_attendable: the past sessions of one hub course, for "I attended"
-- ------------------------------------------------------------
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

-- ===== fixtures: three temporary auth users, one throwaway source, throwaway events + sessions, all rolled back =====
CREATE TEMP TABLE t_u (tag text PRIMARY KEY, id uuid);
INSERT INTO t_u VALUES ('a', gen_random_uuid()), ('b', gen_random_uuid()), ('c', gen_random_uuid());
INSERT INTO auth.users (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u;
INSERT INTO public.user_profiles (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u
ON CONFLICT (id) DO NOTHING;

CREATE TEMP TABLE t_ev (tag text PRIMARY KEY, id integer);
INSERT INTO public.conferences
  (conference_name, source_url, start_date, end_date, city, region, event_format, event_type, abstract_deadline,
   is_on_demand, archived) VALUES
  -- feed fixtures
  ('DRYRUN D2E f1 live future',        'dryrun://d2e/f1', current_date + 10, current_date + 11, 'Leeds', NULL, 'in_person', 'conference', NULL, false, false),
  ('DRYRUN D2E f2 archived 6 months',  'dryrun://d2e/f2', current_date - 181, current_date - 180, 'York', NULL, 'in_person', 'conference', NULL, false, true),
  ('DRYRUN D2E f3 archived 13 months', 'dryrun://d2e/f3', (current_date - interval '13 months')::date - 1, (current_date - interval '13 months')::date,
                                                           'Bath', NULL, 'in_person', 'conference', NULL, false, true),
  ('DRYRUN D2E f4 archived saved late','dryrun://d2e/f4', current_date - 31, current_date - 30, 'Hull', NULL, 'in_person', 'conference', NULL, false, true),
  ('DRYRUN D2E f5 live 13 months',     'dryrun://d2e/f5', (current_date - interval '13 months')::date - 1, (current_date - interval '13 months')::date,
                                                           'Ely', NULL, 'in_person', 'conference', NULL, false, false),
  ('DRYRUN D2E f6 live undated',       'dryrun://d2e/f6', NULL, NULL, NULL, NULL, 'online', 'conference', current_date + 5, false, false),
  ('DRYRUN D2E f7 archived pre-end',   'dryrun://d2e/f7', current_date - 2, current_date + 3, 'Hove', NULL, 'in_person', 'conference', NULL, false, true),
  ('DRYRUN D2E fb B only',             'dryrun://d2e/fb', current_date - 61, current_date - 60, 'Kent', NULL, 'in_person', 'conference', NULL, false, true),
  -- course hubs
  ('DRYRUN D2E h1 live hub',           'dryrun://d2e/h1', current_date + 30, current_date + 30, NULL, NULL, 'in_person', 'course', NULL, false, false),
  ('DRYRUN D2E h2 archived hub',       'dryrun://d2e/h2', current_date - 25, current_date - 20, NULL, NULL, 'in_person', 'course', NULL, false, true),
  ('DRYRUN D2E h3 deleted hub',        'dryrun://d2e/h3', current_date + 30, current_date + 30, NULL, NULL, 'in_person', 'course', NULL, false, false);
INSERT INTO t_ev SELECT substr(source_url, 14), id FROM public.conferences WHERE source_url LIKE 'dryrun://d2e/%';

-- saves (inserted by the dry-run role, so the saved_at trigger keeps these values)
INSERT INTO public.saved_conferences (user_id, conference_id, saved_at)
SELECT (SELECT id FROM t_u WHERE tag='a'), e.id, v.saved_at
  FROM t_ev e JOIN (VALUES
    ('f1', now()),
    ('f2', (current_date - 200)::timestamptz),                          -- saved while live (event ended 180 days ago)
    ('f3', ((current_date - interval '13 months')::date - 20)::timestamptz),
    ('f4', now()),                                                       -- saved 30 days after it ended
    ('f5', ((current_date - interval '13 months')::date - 20)::timestamptz),
    ('f6', now()),
    ('f7', (current_date - 5)::timestamptz),                             -- archived before its end (cancelled)
    ('h2', now())                                                        -- archived hub saved after it ended
  ) AS v(tag, saved_at) ON v.tag = e.tag;
INSERT INTO public.saved_conferences (user_id, conference_id, saved_at)
SELECT (SELECT id FROM t_u WHERE tag='b'), e.id, v.saved_at
  FROM t_ev e JOIN (VALUES
    ('fb', (current_date - 90)::timestamptz),
    ('h2', (current_date - 30)::timestamptz)                             -- archived hub saved while live
  ) AS v(tag, saved_at) ON v.tag = e.tag;

-- course sessions (tag in notes)
CREATE TEMP TABLE t_s (tag text PRIMARY KEY, id uuid);
WITH ins AS (
  INSERT INTO public.course_sessions (course_id, start_date, end_date, start_time, venue_name, city, region, country, notes)
  VALUES
    ((SELECT id FROM t_ev WHERE tag='h1'), current_date - 10, current_date - 9, '09:00', 'DryRun Hall', 'Leeds',
                                           'Yorkshire and the Humber', 'United Kingdom', 'dryrun-s1'),
    ((SELECT id FROM t_ev WHERE tag='h1'), current_date - 40, NULL, NULL, NULL, 'York', NULL, NULL, 'dryrun-s2'),
    ((SELECT id FROM t_ev WHERE tag='h1'), current_date,      NULL, NULL, NULL, 'Hull', NULL, NULL, 'dryrun-s0'),
    ((SELECT id FROM t_ev WHERE tag='h1'), current_date + 30, NULL, NULL, NULL, 'Bath', NULL, NULL, 'dryrun-sf'),
    ((SELECT id FROM t_ev WHERE tag='h1'), current_date - 400, NULL, NULL, NULL, 'Ely', NULL, NULL, 'dryrun-so'),
    ((SELECT id FROM t_ev WHERE tag='h2'), current_date - 25, current_date - 20, NULL, NULL, 'Derby', NULL, NULL, 'dryrun-sh2'),
    ((SELECT id FROM t_ev WHERE tag='h3'), current_date - 5,  NULL, NULL, NULL, 'Ripon', NULL, NULL, 'dryrun-sh3')
  RETURNING id, notes
)
INSERT INTO t_s SELECT substr(notes, 8), id FROM ins;

-- ===== structure =====
DO $$
BEGIN
  -- calendar_feed_events: same signature, result, volatility, definer, grants
  IF pg_get_function_result('public.calendar_feed_events(uuid)'::regprocedure)
     <> 'TABLE(id integer, conference_name text, start_date date, end_date date, city text, region text, event_format text, abstract_deadline date, next_early_bird_deadline date)'
    THEN RAISE EXCEPTION 'FEED FAIL: result columns changed: %', pg_get_function_result('public.calendar_feed_events(uuid)'::regprocedure); END IF;
  IF NOT (SELECT prosecdef AND provolatile = 'v' AND proconfig::text LIKE '%search_path=public, pg_temp%'
            FROM pg_proc WHERE oid = 'public.calendar_feed_events(uuid)'::regprocedure)
    THEN RAISE EXCEPTION 'FEED FAIL: not VOLATILE SECURITY DEFINER with search_path public, pg_temp'; END IF;
  IF (SELECT prosrc FROM pg_proc WHERE oid = 'public.calendar_feed_events(uuid)'::regprocedure) ~* '(price_gbp|tier_label|currency|email|user_profiles)'
    THEN RAISE EXCEPTION 'FEED FAIL: body reads a fee / currency / email column'; END IF;
  IF NOT has_function_privilege('anon','public.calendar_feed_events(uuid)','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.calendar_feed_events(uuid)','EXECUTE')
     OR has_function_privilege('public','public.calendar_feed_events(uuid)','EXECUTE')
    THEN RAISE EXCEPTION 'FEED FAIL: grants changed'; END IF;

  -- course_sessions_attendable
  IF pg_get_function_result('public.course_sessions_attendable(integer)'::regprocedure)
     <> 'TABLE(session_key text, start_date date, end_date date, start_time text, venue_name text, city text, region text, country text)'
    THEN RAISE EXCEPTION 'SESS FAIL: result columns: %', pg_get_function_result('public.course_sessions_attendable(integer)'::regprocedure); END IF;
  IF NOT (SELECT prosecdef AND provolatile = 's' AND proconfig::text LIKE '%search_path=public, pg_temp%'
            FROM pg_proc WHERE oid = 'public.course_sessions_attendable(integer)'::regprocedure)
    THEN RAISE EXCEPTION 'SESS FAIL: not STABLE SECURITY DEFINER with search_path public, pg_temp'; END IF;
  IF (SELECT prosrc FROM pg_proc WHERE oid = 'public.course_sessions_attendable(integer)'::regprocedure)
       ~* '(price_gbp|tier_label|currency|pricing_tiers|booking_url|spots_left|email|user_profiles)'
    THEN RAISE EXCEPTION 'SESS FAIL: body reads a fee / booking / email column'; END IF;
  IF has_function_privilege('anon','public.course_sessions_attendable(integer)','EXECUTE')
     OR has_function_privilege('public','public.course_sessions_attendable(integer)','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.course_sessions_attendable(integer)','EXECUTE')
    THEN RAISE EXCEPTION 'SESS FAIL: function grants'; END IF;

  -- course_session_history: RLS on, no policies, no client privilege, index, trigger
  IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid = 'public.course_session_history'::regclass)
    THEN RAISE EXCEPTION 'HIST FAIL: RLS is off'; END IF;
  IF EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'course_session_history')
    THEN RAISE EXCEPTION 'HIST FAIL: a policy exists'; END IF;
  IF has_table_privilege('anon','public.course_session_history','SELECT,INSERT,UPDATE,DELETE')
     OR has_table_privilege('authenticated','public.course_session_history','SELECT,INSERT,UPDATE,DELETE')
    THEN RAISE EXCEPTION 'HIST FAIL: anon / authenticated hold a table privilege'; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND tablename = 'course_session_history'
                    AND indexdef LIKE '%(course_id, start_date,%')
    THEN RAISE EXCEPTION 'HIST FAIL: no (course_id, start_date, ...) index'; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgrelid = 'public.course_sessions'::regclass AND NOT tgisinternal
                    AND tgname = 'course_sessions_capture_history'
                    AND pg_get_triggerdef(oid) LIKE '%AFTER DELETE ON public.course_sessions FOR EACH ROW%')
    THEN RAISE EXCEPTION 'HIST FAIL: AFTER DELETE row trigger missing'; END IF;
  IF NOT (SELECT prosecdef AND proconfig::text LIKE '%search_path=public, pg_temp%' FROM pg_proc
           WHERE oid = 'public.course_sessions_capture_history()'::regprocedure)
    THEN RAISE EXCEPTION 'HIST FAIL: trigger function not SECURITY DEFINER with fixed search_path'; END IF;
  IF has_function_privilege('authenticated','public.course_sessions_capture_history()','EXECUTE')
     OR has_function_privilege('anon','public.course_sessions_capture_history()','EXECUTE')
    THEN RAISE EXCEPTION 'HIST FAIL: trigger function executable by clients'; END IF;

  -- course_sessions' read policy untouched
  IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'course_sessions'
                    AND cmd = 'SELECT' AND 'authenticated' = ANY (roles))
    THEN RAISE EXCEPTION 'HIST FAIL: course_sessions read policy missing'; END IF;

  -- cpd_entries date CHECKs exist and are validated
  IF (SELECT count(*) FROM pg_constraint WHERE conrelid = 'public.cpd_entries'::regclass AND convalidated
        AND conname IN ('cpd_entries_start_date_range_check', 'cpd_entries_end_date_range_check')) <> 2
    THEN RAISE EXCEPTION 'CPD FAIL: date-range CHECKs missing or not validated'; END IF;
END $$;

-- ===== 1. calendar feed: past saved events for 12 months, security rule, owner only =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  b uuid := (SELECT id FROM t_u WHERE tag='b');
  v_f1 integer := (SELECT id FROM t_ev WHERE tag='f1');
  v_f2 integer := (SELECT id FROM t_ev WHERE tag='f2');
  v_f6 integer := (SELECT id FROM t_ev WHERE tag='f6');
  v_fb integer := (SELECT id FROM t_ev WHERE tag='fb');
  tok_a uuid; tok_b uuid;
  ids_a integer[]; ids_b integer[]; n_unknown int; n_null int;
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;
  tok_a := public.calendar_feed_token();
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', json_build_object('sub', b, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', b::text, true);
  SET LOCAL ROLE authenticated;
  tok_b := public.calendar_feed_token();
  RESET ROLE;

  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  SET LOCAL ROLE anon;
  SELECT array_agg(x.id ORDER BY x.ord) INTO ids_a
    FROM public.calendar_feed_events(tok_a) WITH ORDINALITY AS x(id, conference_name, start_date, end_date, city, region,
         event_format, abstract_deadline, next_early_bird_deadline, ord);
  SELECT array_agg(f.id ORDER BY f.id) INTO ids_b FROM public.calendar_feed_events(tok_b) f;
  SELECT count(*) INTO n_unknown FROM public.calendar_feed_events(gen_random_uuid());
  SELECT count(*) INTO n_null FROM public.calendar_feed_events(NULL);
  RESET ROLE;

  -- A: live future f1, live undated f6 (abstract deadline in 5 days), archived f2 (ended 6 months ago, saved while live);
  -- never f3 (13 months), f4 (saved after it ended), f5 (live but ended 13 months ago), f7 (archived before its end),
  -- h2 (archived hub saved late), fb (B's save)
  IF ids_a IS DISTINCT FROM ARRAY[v_f1, v_f6, v_f2]
    THEN RAISE EXCEPTION 'FEED FAIL: A rows/order % (expected %)', ids_a, ARRAY[v_f1, v_f6, v_f2]; END IF;
  IF EXISTS (SELECT 1 FROM t_ev WHERE tag IN ('f3','f4','f5','f7','fb','h2') AND id = ANY(ids_a))
    THEN RAISE EXCEPTION 'FEED FAIL: an excluded event is in A''s feed'; END IF;
  -- B: only B's own saves, both archived, ended, saved while live: fb (60 days ago) and the hub h2 (20 days ago)
  IF ids_b IS DISTINCT FROM (SELECT array_agg(id ORDER BY id) FROM t_ev WHERE tag IN ('fb','h2'))
    THEN RAISE EXCEPTION 'FEED FAIL: B rows %', ids_b; END IF;
  IF v_f2 = ANY(ids_b) OR v_f1 = ANY(ids_b) THEN RAISE EXCEPTION 'FEED FAIL: B sees A''s saves'; END IF;
  IF n_unknown <> 0 OR n_null <> 0 THEN RAISE EXCEPTION 'FEED FAIL: unknown / NULL token returned rows'; END IF;
  IF (SELECT last_used_at FROM public.calendar_feed_tokens WHERE user_id = a) IS NULL
    THEN RAISE EXCEPTION 'FEED FAIL: last_used_at not stamped'; END IF;
END $$;

-- ===== 2. cpd_entries date range =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  caught boolean;
BEGIN
  caught := FALSE;
  BEGIN
    INSERT INTO public.cpd_entries (user_id, title, start_date, points_status) VALUES (a, 'DRYRUN 1989', DATE '1989-12-31', 'needs_input');
  EXCEPTION WHEN check_violation THEN caught := SQLERRM LIKE '%cpd_entries_start_date_range_check%'; END;
  IF NOT caught THEN RAISE EXCEPTION 'CPD FAIL: start_date 1989-12-31 accepted'; END IF;

  caught := FALSE;
  BEGIN
    INSERT INTO public.cpd_entries (user_id, title, start_date, points_status) VALUES (a, 'DRYRUN 2101', DATE '2101-01-01', 'needs_input');
  EXCEPTION WHEN check_violation THEN caught := SQLERRM LIKE '%cpd_entries_start_date_range_check%'; END;
  IF NOT caught THEN RAISE EXCEPTION 'CPD FAIL: start_date 2101-01-01 accepted'; END IF;

  caught := FALSE;
  BEGIN
    INSERT INTO public.cpd_entries (user_id, title, start_date, end_date, points_status)
    VALUES (a, 'DRYRUN end 2101', DATE '2100-12-30', DATE '2101-01-01', 'needs_input');
  EXCEPTION WHEN check_violation THEN caught := SQLERRM LIKE '%cpd_entries_end_date_range_check%'; END;
  IF NOT caught THEN RAISE EXCEPTION 'CPD FAIL: end_date 2101-01-01 accepted'; END IF;

  -- the bounds themselves are accepted
  INSERT INTO public.cpd_entries (user_id, title, start_date, end_date, points_status)
  VALUES (a, 'DRYRUN bounds lo', DATE '1990-01-01', DATE '1990-01-01', 'needs_input'),
         (a, 'DRYRUN bounds hi', DATE '2100-12-31', DATE '2100-12-31', 'needs_input'),
         (a, 'DRYRUN no end',    DATE '2026-01-01', NULL,               'needs_input');
END $$;

-- ===== 3. history capture: past sessions copied on delete, future ones not, delete never blocked =====
DO $$
DECLARE
  v_h1 integer := (SELECT id FROM t_ev WHERE tag='h1');
  v_h2 integer := (SELECT id FROM t_ev WHERE tag='h2');
  v_h3 integer := (SELECT id FROM t_ev WHERE tag='h3');
  s1 uuid := (SELECT id FROM t_s WHERE tag='s1');
  s2 uuid := (SELECT id FROM t_s WHERE tag='s2');
  sf uuid := (SELECT id FROM t_s WHERE tag='sf');
  so uuid := (SELECT id FROM t_s WHERE tag='so');
  sh2 uuid := (SELECT id FROM t_s WHERE tag='sh2');
  s1b uuid; sx uuid;
  n int; r record;
BEGIN
  DELETE FROM public.course_sessions WHERE id IN (s1, s2, sf, so, sh2);
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 5 THEN RAISE EXCEPTION 'HIST FAIL: delete removed % of 5 rows', n; END IF;
  IF EXISTS (SELECT 1 FROM public.course_sessions WHERE id IN (s1, s2, sf, so, sh2))
    THEN RAISE EXCEPTION 'HIST FAIL: sessions still present after delete'; END IF;
  IF (SELECT array_agg(session_id ORDER BY start_date DESC) FROM public.course_session_history WHERE course_id = v_h1)
     IS DISTINCT FROM ARRAY[s1, s2, so]
    THEN RAISE EXCEPTION 'HIST FAIL: h1 history %', (SELECT array_agg(session_id) FROM public.course_session_history WHERE course_id = v_h1); END IF;
  IF EXISTS (SELECT 1 FROM public.course_session_history WHERE session_id = sf)
    THEN RAISE EXCEPTION 'HIST FAIL: a future session was captured'; END IF;
  IF NOT EXISTS (SELECT 1 FROM public.course_session_history WHERE session_id = sh2 AND course_id = v_h2)
    THEN RAISE EXCEPTION 'HIST FAIL: the archived hub''s past session was not captured'; END IF;
  SELECT * INTO r FROM public.course_session_history WHERE session_id = s1;
  IF r.start_date <> current_date - 10 OR r.end_date <> current_date - 9 OR r.start_time <> '09:00' OR r.venue_name <> 'DryRun Hall'
     OR r.city <> 'Leeds' OR r.region <> 'Yorkshire and the Humber' OR r.country <> 'United Kingdom' OR r.captured_at IS NULL
    THEN RAISE EXCEPTION 'HIST FAIL: s1 snapshot %', r; END IF;

  -- the replace path: same session re-inserted under a new id, deleted again -> still ONE history row, first id kept
  INSERT INTO public.course_sessions (course_id, start_date, end_date, start_time, venue_name, city, region, country)
  VALUES (v_h1, current_date - 10, current_date - 9, '09:00', 'DryRun Hall', 'Leeds', 'Yorkshire and the Humber', 'United Kingdom')
  RETURNING id INTO s1b;
  DELETE FROM public.course_sessions WHERE id = s1b;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 1 THEN RAISE EXCEPTION 'HIST FAIL: duplicate delete removed % rows', n; END IF;
  IF (SELECT count(*) FROM public.course_session_history WHERE course_id = v_h1 AND start_date = current_date - 10) <> 1
     OR EXISTS (SELECT 1 FROM public.course_session_history WHERE session_id = s1b)
    THEN RAISE EXCEPTION 'HIST FAIL: the re-inserted copy made a second history row'; END IF;

  -- a capture error never blocks the delete (forced with a throwaway trigger on the history table)
  CREATE FUNCTION public.dryrun_d2e_fail_history() RETURNS trigger LANGUAGE plpgsql AS
    $f$ BEGIN RAISE EXCEPTION 'dry run: forced capture failure'; END $f$;
  CREATE TRIGGER dryrun_fail_history BEFORE INSERT ON public.course_session_history
    FOR EACH ROW EXECUTE FUNCTION public.dryrun_d2e_fail_history();
  INSERT INTO public.course_sessions (course_id, start_date, city) VALUES (v_h1, current_date - 3, 'Selby') RETURNING id INTO sx;
  DELETE FROM public.course_sessions WHERE id = sx;
  GET DIAGNOSTICS n = ROW_COUNT;
  DROP TRIGGER dryrun_fail_history ON public.course_session_history;
  DROP FUNCTION public.dryrun_d2e_fail_history();
  IF n <> 1 OR EXISTS (SELECT 1 FROM public.course_sessions WHERE id = sx)
    THEN RAISE EXCEPTION 'HIST FAIL: a failing capture blocked the delete'; END IF;
  IF EXISTS (SELECT 1 FROM public.course_session_history WHERE session_id = sx)
    THEN RAISE EXCEPTION 'HIST FAIL: forced failure still wrote a row'; END IF;

  -- deleting the course itself (cascade to its sessions) succeeds and leaves no history behind
  DELETE FROM public.conferences WHERE id = v_h3;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 1 THEN RAISE EXCEPTION 'HIST FAIL: course delete removed % rows', n; END IF;
  IF EXISTS (SELECT 1 FROM public.course_session_history WHERE course_id = v_h3)
     OR EXISTS (SELECT 1 FROM public.course_sessions WHERE course_id = v_h3)
    THEN RAISE EXCEPTION 'HIST FAIL: rows left for a deleted course'; END IF;

  -- a current session with the same natural key as a history row (re-inserted, not yet deleted)
  INSERT INTO public.course_sessions (course_id, start_date, city, notes) VALUES (v_h1, current_date - 40, 'York', 'dryrun-s2c');
END $$;

-- ===== 4. course_sessions_attendable =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  b uuid := (SELECT id FROM t_u WHERE tag='b');
  v_h1 integer := (SELECT id FROM t_ev WHERE tag='h1');
  v_h2 integer := (SELECT id FROM t_ev WHERE tag='h2');
  v_f1 integer := (SELECT id FROM t_ev WHERE tag='f1');
  k1 text := (SELECT id FROM t_s WHERE tag='s1')::text;
  k2 text := (SELECT id FROM t_s WHERE tag='s2')::text;
  k0 text := (SELECT id FROM t_s WHERE tag='s0')::text;
  kh2 text := (SELECT id FROM t_s WHERE tag='sh2')::text;
  keys_a text[]; keys_a_h2 text[]; keys_b_h2 text[]; n_hub1 int; n_nonhub int; n_unknown int; n_null int;
  r record;
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;
  SELECT array_agg(x.session_key ORDER BY x.ord) INTO keys_a
    FROM public.course_sessions_attendable(v_h1) WITH ORDINALITY AS x(session_key, start_date, end_date, start_time, venue_name,
         city, region, country, ord);
  SELECT * INTO r FROM public.course_sessions_attendable(v_h1) s WHERE s.session_key = k1;
  SELECT array_agg(s.session_key) INTO keys_a_h2 FROM public.course_sessions_attendable(v_h2) s;
  SELECT count(*) INTO n_nonhub FROM public.course_sessions_attendable(v_f1);
  SELECT count(*) INTO n_unknown FROM public.course_sessions_attendable(-1);
  SELECT count(*) INTO n_null FROM public.course_sessions_attendable(NULL);
  RESET ROLE;

  -- live hub: today's current session + history s1 (-10) + s2 (-40), newest first; never the future one, never s_old
  -- (400 days), never the re-inserted s2 copy (history key wins), never the re-inserted s1 copy
  IF keys_a IS DISTINCT FROM ARRAY[k0, k1, k2]
    THEN RAISE EXCEPTION 'SESS FAIL: h1 keys % (expected %)', keys_a, ARRAY[k0, k1, k2]; END IF;
  IF r.start_date <> current_date - 10 OR r.end_date <> current_date - 9 OR r.start_time <> '09:00' OR r.venue_name <> 'DryRun Hall'
     OR r.city <> 'Leeds' OR r.region <> 'Yorkshire and the Humber' OR r.country <> 'United Kingdom'
    THEN RAISE EXCEPTION 'SESS FAIL: s1 snapshot %', r; END IF;
  -- archived hub A saved AFTER it ended: nothing
  IF keys_a_h2 IS NOT NULL THEN RAISE EXCEPTION 'SESS FAIL: archived hub enumerated by a late save %', keys_a_h2; END IF;
  IF n_nonhub <> 0 OR n_unknown <> 0 OR n_null <> 0
    THEN RAISE EXCEPTION 'SESS FAIL: non-hub / unknown / NULL id returned rows (%, %, %)', n_nonhub, n_unknown, n_null; END IF;

  -- archived hub B saved while live: its captured session
  PERFORM set_config('request.jwt.claims', json_build_object('sub', b, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', b::text, true);
  SET LOCAL ROLE authenticated;
  SELECT array_agg(s.session_key) INTO keys_b_h2 FROM public.course_sessions_attendable(v_h2) s;
  RESET ROLE;
  IF keys_b_h2 IS DISTINCT FROM ARRAY[kh2] THEN RAISE EXCEPTION 'SESS FAIL: B archived hub keys %', keys_b_h2; END IF;

  -- a third user who never saved the archived hub: nothing; live hub: same rows as A (no user data in the answer)
  PERFORM set_config('request.jwt.claims', json_build_object('sub', (SELECT id FROM t_u WHERE tag='c'), 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', (SELECT id FROM t_u WHERE tag='c')::text, true);
  SET LOCAL ROLE authenticated;
  SELECT count(*) INTO n_hub1 FROM public.course_sessions_attendable(v_h2);
  RESET ROLE;
  IF n_hub1 <> 0 THEN RAISE EXCEPTION 'SESS FAIL: unsaved archived hub returned % rows', n_hub1; END IF;
END $$;

-- 100-row cap, newest first
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  v_h1 integer := (SELECT id FROM t_ev WHERE tag='h1');
  n int; newest date;
BEGIN
  INSERT INTO public.course_sessions (course_id, start_date, city)
  SELECT v_h1, current_date - 100 - g, 'Cap ' || g FROM generate_series(1, 150) g;
  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;
  SELECT count(*), max(s.start_date) INTO n, newest FROM public.course_sessions_attendable(v_h1) s;
  RESET ROLE;
  IF n <> 100 OR newest <> current_date THEN RAISE EXCEPTION 'SESS FAIL: cap returned % rows, newest %', n, newest; END IF;
END $$;

-- ===== no user id / anon =====
DO $$
DECLARE caught boolean; n int; v_h1 integer := (SELECT id FROM t_ev WHERE tag='h1');
BEGIN
  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  caught := FALSE;
  SET LOCAL ROLE authenticated;
  BEGIN SELECT count(*) INTO n FROM public.course_sessions_attendable(v_h1);
  EXCEPTION WHEN insufficient_privilege THEN caught := SQLERRM LIKE '%Sign in required%'; END;
  RESET ROLE;
  IF NOT caught THEN RAISE EXCEPTION 'SESS FAIL: NULL auth.uid() not refused with 42501'; END IF;
  caught := FALSE;
  SET LOCAL ROLE anon;
  BEGIN SELECT count(*) INTO n FROM public.course_sessions_attendable(v_h1);
  EXCEPTION WHEN insufficient_privilege THEN caught := SQLERRM NOT LIKE '%Sign in required%'; END;
  RESET ROLE;
  IF NOT caught THEN RAISE EXCEPTION 'SESS FAIL: anon could EXECUTE course_sessions_attendable'; END IF;
  caught := FALSE;
  SET LOCAL ROLE anon;
  BEGIN SELECT count(*) INTO n FROM public.course_session_history;
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  RESET ROLE;
  IF NOT caught THEN RAISE EXCEPTION 'HIST FAIL: anon can read course_session_history'; END IF;
  caught := FALSE;
  SET LOCAL ROLE authenticated;
  BEGIN SELECT count(*) INTO n FROM public.course_session_history;
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  RESET ROLE;
  IF NOT caught THEN RAISE EXCEPTION 'HIST FAIL: authenticated can read course_session_history'; END IF;
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;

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

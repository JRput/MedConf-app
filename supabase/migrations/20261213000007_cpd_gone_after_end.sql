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
--      Backfill: rows whose last read was error_page get the London date of that read (about 39 rows on 2026-12-13;
--      this UPDATE fires the conferences row triggers for those rows only).
--   2. CREATE OR REPLACE of calendar_feed_events(uuid), my_attendable_events(integer), course_sessions_attendable(integer):
--      same signatures, columns, grants and caps; the ONLY change from 20261213000005 is one condition in the ARCHIVED
--      branch of each. An archived row is excluded only when
--          (gone_on IS NOT NULL AND gone_on <= COALESCE(end_date, start_date))       -- went away on/before its last day
--       OR (gone_on IS NULL AND last_detail_outcome = 'error_page')                  -- safety net (no date recorded)
--      A row that went away after its end keeps counting. Live rows are unchanged.
-- No policy or grant change (authenticated reads conferences through the existing table grant + RLS). Idempotent.
-- No BEGIN/COMMIT (the applier wraps). Rollback: 20261213000007_cpd_gone_after_end_rollback.sql (the 000005 bodies +
-- DROP COLUMN gone_on). Dry run: dry_run_20261213h_cpd.sql.
-- Apply: cd medconf-scraper && ./.venv/bin/python apply_migration.py ../supabase/migrations/20261213000007_cpd_gone_after_end.sql
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- 0. conferences.gone_on + backfill
ALTER TABLE public.conferences ADD COLUMN IF NOT EXISTS gone_on date NULL;

COMMENT ON COLUMN public.conferences.gone_on IS
  'Europe/London date of the FIRST error_page read of the event''s own page (404 / 410 or a cancelled title / first h1). '
  'Set once by the scraper''s read bookkeeping (service role), cleared by an ok read. The CPD functions exclude an archived '
  'row only when gone_on <= COALESCE(end_date, start_date) (gone before its date). Migration 20261213000007.';

UPDATE public.conferences
   SET gone_on = (last_detail_attempt_at AT TIME ZONE 'Europe/London')::date
 WHERE last_detail_outcome = 'error_page'
   AND gone_on IS NULL;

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
            -- 20261213000007: excluded only when the page went away (first error_page read, London date) on or
            -- before the event's last day; error_page with no recorded date = excluded (safety net)
            AND NOT ((c.gone_on IS NOT NULL AND c.gone_on <= COALESCE(c.end_date, c.start_date))
                     OR (c.gone_on IS NULL AND c.last_detail_outcome IS NOT DISTINCT FROM 'error_page'))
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
              -- 20261213000007: excluded only when the page went away (first error_page read, London date) on or
              -- before the event's last day; error_page with no recorded date = excluded (safety net)
              AND NOT ((c.gone_on IS NOT NULL AND c.gone_on <= COALESCE(c.end_date, c.start_date))
                       OR (c.gone_on IS NULL AND c.last_detail_outcome IS NOT DISTINCT FROM 'error_page'))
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
                          -- 20261213000007: excluded only when the page went away (first error_page read, London date) on or
                          -- before the event's last day; error_page with no recorded date = excluded (safety net)
                          AND NOT ((c.gone_on IS NOT NULL AND c.gone_on <= COALESCE(c.end_date, c.start_date))
                                   OR (c.gone_on IS NULL AND c.last_detail_outcome IS NOT DISTINCT FROM 'error_page'))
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

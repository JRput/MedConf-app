-- Rollback of 20261213000004_cpd_feed_history_sessions.sql. No BEGIN/COMMIT (the applier wraps).
--   1. calendar_feed_events: back to the 20261213000000 definition (saved, non-archived events only).
--   2. cpd_entries: the two date-range CHECKs are dropped (no data change).
--   3. course_sessions: the capture trigger and its function are dropped (the table itself is untouched).
--      course_session_history is DROPPED WITH ITS ROWS -- the past sessions it captured are lost. Copy it first
--      (e.g. CREATE TABLE ... AS SELECT * FROM public.course_session_history) if they may be needed again.
--   4. course_sessions_attendable is dropped (the website's session picker then hides: the RPC is missing).
SET LOCAL lock_timeout = '10s';

DROP FUNCTION IF EXISTS public.course_sessions_attendable(integer);

DROP TRIGGER IF EXISTS course_sessions_capture_history ON public.course_sessions;
DROP FUNCTION IF EXISTS public.course_sessions_capture_history();
DROP TABLE IF EXISTS public.course_session_history;

ALTER TABLE public.cpd_entries DROP CONSTRAINT IF EXISTS cpd_entries_start_date_range_check;
ALTER TABLE public.cpd_entries DROP CONSTRAINT IF EXISTS cpd_entries_end_date_range_check;

-- calendar_feed_events: the 20261213000000 text, verbatim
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
  v_user uuid;
  v_last timestamptz;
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
     AND c.archived = FALSE
   ORDER BY GREATEST(c.start_date, c.end_date, c.abstract_deadline, eb.next_early_bird_deadline) DESC NULLS LAST,
            c.id DESC
   LIMIT 500;
END $$;

REVOKE ALL ON FUNCTION public.calendar_feed_events(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.calendar_feed_events(uuid) TO anon, authenticated;

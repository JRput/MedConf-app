-- GENERATED from 20261214000010_feed_may_be_cancelled.sql + asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes (migration text below is byte-identical to the file).
-- Asserts: may_be_cancelled column present (boolean, last), SECURITY DEFINER, search_path, ACL identical to before,
-- anon/authenticated can still EXECUTE, a real token's row count unchanged, flag = cancel_notice IS NOT NULL on fixtures.

BEGIN;

CREATE TEMP TABLE t_before AS
  SELECT p.proacl::text AS acl, p.prosecdef, p.proconfig::text AS cfg, pg_get_function_result(p.oid) AS res
    FROM pg_proc p WHERE p.oid = 'public.calendar_feed_events(uuid)'::regprocedure;
CREATE TEMP TABLE t_rows_before AS
  SELECT t.token, (SELECT count(*) FROM public.calendar_feed_events(t.token)) AS n
    FROM (SELECT token FROM public.calendar_feed_tokens ORDER BY created_at NULLS LAST LIMIT 1) t;

-- D4-FEED (2026-12-14): the calendar feed carries the cancellation notice. calendar_feed_events() additionally returns
-- may_be_cancelled boolean (= conferences.cancel_notice IS NOT NULL; a boolean only, never the sentence). Body otherwise
-- identical to 20261213000007 (same rows, same order, same 500 cap, same token stamping). A RETURNS TABLE change needs
-- DROP + CREATE; grants are re-applied exactly as before. Rollback: 20261214000010_feed_may_be_cancelled_rollback.sql.

-- calendar_feed_events + may_be_cancelled (D4-FEED)
DROP FUNCTION IF EXISTS public.calendar_feed_events(uuid);
CREATE FUNCTION public.calendar_feed_events(p_token uuid)
RETURNS TABLE (
  id                       integer,
  conference_name          text,
  start_date               date,
  end_date                 date,
  city                     text,
  region                   text,
  event_format             text,
  abstract_deadline        date,
  next_early_bird_deadline date,
  may_be_cancelled         boolean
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
         eb.next_early_bird_deadline,
         (c.cancel_notice IS NOT NULL)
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

DO $$
DECLARE b record; a record; n_after bigint; tok uuid; n_before bigint; v_user uuid; cid integer; flag boolean; plain boolean;
BEGIN
  SELECT * INTO b FROM t_before;
  SELECT p.proacl::text AS acl, p.prosecdef, p.proconfig::text AS cfg, pg_get_function_result(p.oid) AS res INTO a
    FROM pg_proc p WHERE p.oid = 'public.calendar_feed_events(uuid)'::regprocedure;
  IF replace(b.res, 'date)', 'date, may_be_cancelled boolean)') <> a.res THEN RAISE EXCEPTION 'FAIL: columns % -> %', b.res, a.res; END IF;
  IF a.prosecdef IS NOT TRUE THEN RAISE EXCEPTION 'FAIL: not SECURITY DEFINER'; END IF;
  IF a.cfg IS DISTINCT FROM b.cfg OR a.cfg NOT LIKE '%search_path=public, pg_temp%' THEN RAISE EXCEPTION 'FAIL: search_path % (was %)', a.cfg, b.cfg; END IF;
  IF a.acl IS DISTINCT FROM b.acl THEN RAISE EXCEPTION 'FAIL: ACL changed % -> %', b.acl, a.acl; END IF;
  IF NOT has_function_privilege('anon', 'public.calendar_feed_events(uuid)', 'EXECUTE') THEN RAISE EXCEPTION 'FAIL: anon cannot execute'; END IF;
  IF NOT has_function_privilege('authenticated', 'public.calendar_feed_events(uuid)', 'EXECUTE') THEN RAISE EXCEPTION 'FAIL: authenticated cannot execute'; END IF;

  SELECT token, n INTO tok, n_before FROM t_rows_before;
  IF tok IS NOT NULL THEN
    SELECT count(*) INTO n_after FROM public.calendar_feed_events(tok);
    IF n_after <> n_before THEN RAISE EXCEPTION 'FAIL: rows % -> %', n_before, n_after; END IF;

    SELECT user_id INTO v_user FROM public.calendar_feed_tokens WHERE token = tok;
    INSERT INTO public.conferences (conference_name, source_url, start_date, end_date, archived, cancel_notice)
      VALUES ('D4FEED flagged', 'dryrun://d4feed/flag', current_date + 30, current_date + 31, FALSE, 'Cancelled due to X') RETURNING id INTO cid;
    INSERT INTO public.saved_conferences (user_id, conference_id) VALUES (v_user, cid);
    SELECT f.may_be_cancelled INTO flag FROM public.calendar_feed_events(tok) f WHERE f.id = cid;
    INSERT INTO public.conferences (conference_name, source_url, start_date, end_date, archived)
      VALUES ('D4FEED plain', 'dryrun://d4feed/plain', current_date + 30, current_date + 31, FALSE) RETURNING id INTO cid;
    INSERT INTO public.saved_conferences (user_id, conference_id) VALUES (v_user, cid);
    SELECT f.may_be_cancelled INTO plain FROM public.calendar_feed_events(tok) f WHERE f.id = cid;
    IF flag IS DISTINCT FROM TRUE OR plain IS DISTINCT FROM FALSE THEN RAISE EXCEPTION 'FAIL: flag % / plain %', flag, plain; END IF;
  END IF;

  RAISE NOTICE 'D4FEED OK: result "%"; acl %; sample token %; rows before % after %', a.res, a.acl, (tok IS NOT NULL), n_before, n_after;
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;

-- ============================================================
-- Ticket R-T4 (owner, 2026-12-14) -- public specialty / society pages become a TEASER, and the homepage tiles count
-- what those pages count.
--
--   Owner item 3: "Homepage specialty/society tile counts must match what the public pages show (dated, upcoming,
--                  next 12 months)."
--   Owner item 4: "Public specialty and society pages must not show the full list: show the next 10 upcoming events
--                  ... The public data function returns at most 10 events plus the total count (never the rest, so
--                  it can't be read from the page source)."
--
-- Three changes, one transaction (no BEGIN/COMMIT: the applier wraps):
--
-- 1. NEW public.landing_window(p_start date, p_end date, p_on_demand boolean) -> boolean.
--    The ONE definition of the public pages' date window, used by BOTH landing_events and home_preview so the page
--    total and the homepage tile can never drift apart: dated (start_date NOT NULL), not on-demand (an on-demand
--    row's start_date is an access deadline, not an event date), upcoming or running (start_date >= today OR
--    end_date >= today), starting within the next 12 months (start_date <= today + 12 months). Exactly the window
--    of migration 20261213000008, moved into one place. Never NULL (COALESCE). Not callable by PUBLIC / anon /
--    authenticated (service_role only, the is_non_clinical pattern); the SECURITY DEFINER callers run as the owner.
--
-- 2. public.landing_events(p_kind, p_key, p_specialty_raw) -- DROP + CREATE (the result type gains a column).
--    Same arguments, same input caps, same row rules (non-archived; landing_window; clinical only except the
--    leadership-management specialty parent; society = exact scraper_sources.society code; specialty =
--    ANY(p_specialty_raw), the website's expandSpecialtyFilter([slug])), same ORDER BY start_date, id.
--    NOW: LIMIT 10 (was 200) and a 14th column total_count integer = the number of rows matching the same WHERE
--    clause (count(*) OVER () computed BEFORE the LIMIT), repeated on every returned row. No offset / page / limit
--    argument exists, so no argument returns anything after row 10 of a given (kind, key, raw list). Zero matching
--    rows -> zero rows (the website reads total 0). The 13 public columns are unchanged (never fees, CPD, deadlines,
--    venue, URLs, descriptions or the cancel sentence: may_be_cancelled stays a boolean; location_sample stays NULL
--    unless schedule_type = 'sessions').
--    Grants re-established exactly as live: REVOKE ALL FROM PUBLIC; EXECUTE to anon, authenticated, service_role.
--    Why a column and not a second scalar function (Level 2): one round trip, and the rows and the count come from
--    ONE statement / snapshot, so "N more" can never disagree with the rows shown; one function to grant and test.
--
-- 3. public.home_preview() -- CREATE OR REPLACE, same grants. Every existing key is byte-identical (the dry run
--    compares old vs new output inside the transaction). Two NEW keys:
--      landing_specialties: [{specialty, count}] per RAW specialty value, LIMIT 400 (the p_specialty_raw cap)
--      landing_societies:   [{society, count}]  per society code,       LIMIT 200
--    counted with the landing_events row rules for a clinical page (non-archived, is_non_clinical = FALSE,
--    landing_window). The homepage sums landing_specialties over expandSpecialtyFilter([slug]) -- exactly the list
--    the specialty page passes -- so tile = page total (rows have one specialty each, so per-raw counts add up).
--    The old specialties / societies arrays (all upcoming incl. undated / > 12 months) stay for the hero chips,
--    which open the directory, not the public page. Anonymous callers learn nothing new: each count is already the
--    total_count of a landing_events call.
--
-- Rollback: 20261214000020_landing_teaser_rollback.sql (restores the 20261213000008 landing_events and the
-- pre-migration home_preview verbatim, drops landing_window). Dry run: dry_run_20261214k_landing_teaser.sql.
-- Deploy order: either order works. Old website + new function: lists 10 rows (its intro then under-counts until
-- the website deploys). New website + old function: no total_count -> total = rows returned (<= 200) and the page
-- still renders only 10 rows; tiles fall back to the old arrays when the new keys are absent.
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- ------------------------------------------------------------ 1. the shared window
CREATE OR REPLACE FUNCTION public.landing_window(p_start date, p_end date, p_on_demand boolean)
RETURNS boolean
LANGUAGE sql
STABLE
SET search_path = pg_catalog
AS $$
  SELECT COALESCE(
           p_start IS NOT NULL
           AND COALESCE(p_on_demand, FALSE) = FALSE
           AND (p_start >= current_date OR p_end >= current_date)
           AND p_start <= (current_date + interval '12 months')::date,
           FALSE)
$$;

REVOKE EXECUTE ON FUNCTION public.landing_window(date, date, boolean) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.landing_window(date, date, boolean) TO service_role;

COMMENT ON FUNCTION public.landing_window(date, date, boolean) IS
  'Ticket R-T4: the public specialty/society pages'' date window (dated, not on-demand, upcoming or running, starts within 12 months). Shared by landing_events and home_preview (landing_* keys) so page totals and homepage tiles agree. Migration 20261214000020.';

-- ------------------------------------------------------------ 2. landing_events: 10 rows + total_count
DROP FUNCTION IF EXISTS public.landing_events(text, text, text[]);

CREATE FUNCTION public.landing_events(p_kind text, p_key text, p_specialty_raw text[] DEFAULT NULL)
RETURNS TABLE (
  id               integer,
  conference_name  text,
  start_date       date,
  end_date         date,
  city             text,
  country          text,
  event_format     text,
  event_type       text,
  society          text,
  schedule_type    text,
  location_count   integer,
  location_sample  text[],
  may_be_cancelled boolean,
  total_count      integer
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
#variable_conflict use_column
DECLARE
  v_leader  boolean := FALSE;
BEGIN
  -- Input validation: anything unexpected is zero rows, never an error.
  IF p_kind IS NULL OR p_kind NOT IN ('specialty', 'society') THEN
    RETURN;
  END IF;
  IF p_key IS NULL OR length(p_key) < 1 OR length(p_key) > 100 THEN
    RETURN;
  END IF;

  IF p_kind = 'society' THEN
    RETURN QUERY
    SELECT c.id, c.conference_name, c.start_date, c.end_date, c.city, c.country,
           c.event_format, c.event_type, s.society,
           c.schedule_type, c.location_count,
           CASE WHEN c.schedule_type = 'sessions' THEN c.location_sample END,
           (c.cancel_notice IS NOT NULL),
           (count(*) OVER ())::integer
      FROM public.conferences c
      JOIN public.scraper_sources s ON s.id = c.source_id
     WHERE s.society = p_key
       AND c.archived = FALSE
       AND c.is_non_clinical = FALSE
       AND public.landing_window(c.start_date, c.end_date, c.is_on_demand)
     ORDER BY c.start_date ASC, c.id ASC
     LIMIT 10;
    RETURN;
  END IF;

  -- p_kind = 'specialty'
  IF p_key !~ '^[a-z][a-z0-9-]{0,63}$' THEN
    RETURN;
  END IF;
  IF p_specialty_raw IS NULL OR cardinality(p_specialty_raw) < 1 OR cardinality(p_specialty_raw) > 400 THEN
    RETURN;
  END IF;
  IF EXISTS (SELECT 1 FROM unnest(p_specialty_raw) AS r(v) WHERE r.v IS NULL OR length(r.v) < 1 OR length(r.v) > 200) THEN
    RETURN;
  END IF;
  v_leader := (p_key = 'leadership-management');

  RETURN QUERY
  SELECT c.id, c.conference_name, c.start_date, c.end_date, c.city, c.country,
         c.event_format, c.event_type, s.society,
         c.schedule_type, c.location_count,
         CASE WHEN c.schedule_type = 'sessions' THEN c.location_sample END,
         (c.cancel_notice IS NOT NULL),
         (count(*) OVER ())::integer
    FROM public.conferences c
    LEFT JOIN public.scraper_sources s ON s.id = c.source_id
   WHERE c.specialty = ANY (p_specialty_raw)
     AND c.archived = FALSE
     AND (v_leader OR c.is_non_clinical = FALSE)
     AND public.landing_window(c.start_date, c.end_date, c.is_on_demand)
   ORDER BY c.start_date ASC, c.id ASC
   LIMIT 10;
END $$;

REVOKE ALL ON FUNCTION public.landing_events(text, text, text[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.landing_events(text, text, text[]) TO anon, authenticated, service_role;

COMMENT ON FUNCTION public.landing_events(text, text, text[]) IS
  'UX Brief E §5 + ticket R-T4: public specialty/society landing pages. 13 public columns only (names, dates, places, society, format, type, location count/sample, may-be-cancelled flag; no fees, CPD, deadlines) plus total_count; at most 10 rows (the next 10), next 12 months (landing_window), clinical only except the leadership-management parent. Migrations 20261213000008, 20261214000020.';

-- ------------------------------------------------------------ 3. home_preview: + landing_specialties / landing_societies
CREATE OR REPLACE FUNCTION public.home_preview()
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  WITH live AS (
    SELECT c.id, c.conference_name, c.specialty, c.event_format, c.start_date,
           c.end_date, c.abstract_open, c.abstract_deadline, s.society,
           c.schedule_type, c.location_count
    FROM public.conferences c
    LEFT JOIN public.scraper_sources s ON s.id = c.source_id
    WHERE c.archived = FALSE
      AND c.is_non_clinical = FALSE
      AND (c.start_date IS NULL OR c.start_date >= current_date OR c.end_date >= current_date)
  ),
  month_rows AS (
    SELECT * FROM live
    WHERE start_date IS NOT NULL
      AND start_date <= (date_trunc('month', current_date) + interval '1 month' - interval '1 day')::date
      AND (end_date >= current_date OR (end_date IS NULL AND start_date >= current_date))
  ),
  closing AS (
    SELECT * FROM live WHERE abstract_open IS TRUE AND abstract_deadline >= current_date
  ),
  closing_window AS (
    SELECT * FROM closing WHERE abstract_deadline <= current_date + 14
  ),
  closing_list AS (
    SELECT id, conference_name, society, abstract_deadline
    FROM (
      SELECT * FROM closing_window
      UNION ALL
      SELECT * FROM closing WHERE NOT EXISTS (SELECT 1 FROM closing_window)
    ) u
    ORDER BY abstract_deadline ASC, id ASC
    LIMIT 5
  ),
  spec AS (
    SELECT specialty, count(*) AS n FROM live
    WHERE specialty IS NOT NULL AND specialty <> ''
    GROUP BY specialty ORDER BY n DESC, specialty ASC LIMIT 200
  ),
  soc AS (
    SELECT society, count(*) AS n FROM live
    WHERE society IS NOT NULL AND society <> ''
    GROUP BY society ORDER BY n DESC, society ASC LIMIT 40
  ),
  -- Ticket R-T4: the public pages' rows (landing_events, clinical page): same table rules + landing_window.
  landing_live AS (
    SELECT c.specialty, s.society
    FROM public.conferences c
    LEFT JOIN public.scraper_sources s ON s.id = c.source_id
    WHERE c.archived = FALSE
      AND c.is_non_clinical = FALSE
      AND public.landing_window(c.start_date, c.end_date, c.is_on_demand)
  ),
  landing_spec AS (
    SELECT specialty, count(*) AS n FROM landing_live
    WHERE specialty IS NOT NULL AND specialty <> ''
    GROUP BY specialty ORDER BY n DESC, specialty ASC LIMIT 400
  ),
  landing_soc AS (
    SELECT society, count(*) AS n FROM landing_live
    WHERE society IS NOT NULL AND society <> ''
    GROUP BY society ORDER BY n DESC, society ASC LIMIT 200
  )
  SELECT jsonb_build_object(
    'counts', jsonb_build_object(
      'events', (SELECT count(*) FROM live),
      'societies', (SELECT count(DISTINCT society) FROM live WHERE society IS NOT NULL AND society <> ''),
      'specialties', (SELECT count(DISTINCT specialty) FROM live WHERE specialty IS NOT NULL AND specialty <> ''),
      'closing_soon', (SELECT count(*) FROM closing_window),
      'this_month', (SELECT count(*) FROM month_rows),
      'online_this_month', (SELECT count(*) FROM month_rows WHERE event_format = 'online'),
      'active_sources', (SELECT count(*) FROM public.scraper_sources WHERE active = TRUE),
      'non_clinical', (SELECT count(*) FROM public.conferences c
                       WHERE c.archived = FALSE AND c.is_non_clinical = TRUE
                         AND (c.start_date IS NULL OR c.start_date >= current_date OR c.end_date >= current_date))
    ),
    'closing_soon', COALESCE((
      SELECT jsonb_agg(jsonb_build_object(
               'id', id, 'name', conference_name, 'society', society,
               'days_left', (abstract_deadline - current_date))
             ORDER BY abstract_deadline ASC, id ASC)
      FROM closing_list), '[]'::jsonb),
    'this_month', COALESCE((
      SELECT jsonb_agg(jsonb_build_object(
               'id', id, 'name', conference_name, 'society', society,
               'start_date', start_date, 'end_date', end_date,
               'schedule_type', schedule_type, 'location_count', location_count)
             ORDER BY start_date ASC, id ASC)
      FROM (SELECT * FROM month_rows ORDER BY start_date ASC, id ASC LIMIT 12) m), '[]'::jsonb),
    'specialties', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('specialty', specialty, 'count', n) ORDER BY n DESC, specialty ASC)
      FROM spec), '[]'::jsonb),
    'societies', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('society', society, 'count', n) ORDER BY n DESC, society ASC)
      FROM soc), '[]'::jsonb),
    'landing_specialties', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('specialty', specialty, 'count', n) ORDER BY n DESC, specialty ASC)
      FROM landing_spec), '[]'::jsonb),
    'landing_societies', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('society', society, 'count', n) ORDER BY n DESC, society ASC)
      FROM landing_soc), '[]'::jsonb)
  );
$$;
REVOKE ALL ON FUNCTION public.home_preview() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.home_preview() TO anon, authenticated;

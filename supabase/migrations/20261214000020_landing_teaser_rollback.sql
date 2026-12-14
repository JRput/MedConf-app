-- Rollback of 20261214000020_landing_teaser.sql. No BEGIN/COMMIT (the applier wraps).
-- Restores, verbatim, the live definitions from before the migration:
--   * public.landing_events as created by 20261213000008_landing_events.sql (13 columns, LIMIT 200) -- DROP + CREATE
--     because the result type loses total_count; grants as live: REVOKE ALL FROM PUBLIC, EXECUTE to anon,
--     authenticated, service_role; its comment.
--   * public.home_preview as in supabase_schema.sql before the migration (no landing_specialties / landing_societies).
--   * DROP public.landing_window (nothing else uses it once the two functions above are restored).
-- Deploy note: the R-T4 website tolerates both (no total_count -> total = rows returned, page still renders 10 rows;
-- no landing_* keys -> tiles use the old specialties / societies arrays).
SET LOCAL lock_timeout = '10s';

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
  may_be_cancelled boolean
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
#variable_conflict use_column
DECLARE
  v_today   date := current_date;
  v_horizon date := (current_date + interval '12 months')::date;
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
           (c.cancel_notice IS NOT NULL)
      FROM public.conferences c
      JOIN public.scraper_sources s ON s.id = c.source_id
     WHERE s.society = p_key
       AND c.archived = FALSE
       AND c.is_non_clinical = FALSE
       AND COALESCE(c.is_on_demand, FALSE) = FALSE
       AND c.start_date IS NOT NULL
       AND (c.start_date >= v_today OR c.end_date >= v_today)
       AND c.start_date <= v_horizon
     ORDER BY c.start_date ASC, c.id ASC
     LIMIT 200;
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
           (c.cancel_notice IS NOT NULL)
    FROM public.conferences c
    LEFT JOIN public.scraper_sources s ON s.id = c.source_id
   WHERE c.specialty = ANY (p_specialty_raw)
     AND c.archived = FALSE
     AND (v_leader OR c.is_non_clinical = FALSE)
     AND COALESCE(c.is_on_demand, FALSE) = FALSE
     AND c.start_date IS NOT NULL
     AND (c.start_date >= v_today OR c.end_date >= v_today)
     AND c.start_date <= v_horizon
   ORDER BY c.start_date ASC, c.id ASC
   LIMIT 200;
END $$;

REVOKE ALL ON FUNCTION public.landing_events(text, text, text[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.landing_events(text, text, text[]) TO anon, authenticated, service_role;

COMMENT ON FUNCTION public.landing_events(text, text, text[]) IS
  'UX Brief E §5: public specialty/society landing pages. 13 public columns only (names, dates, places, society, format, type, location count/sample, may-be-cancelled flag; no fees, CPD, deadlines), max 200 rows, next 12 months, no on-demand/undated rows, clinical only except the leadership-management parent. Migration 20261213000008.';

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
      FROM soc), '[]'::jsonb)
  );
$$;
REVOKE ALL ON FUNCTION public.home_preview() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.home_preview() TO anon, authenticated;

DROP FUNCTION IF EXISTS public.landing_window(date, date, boolean);

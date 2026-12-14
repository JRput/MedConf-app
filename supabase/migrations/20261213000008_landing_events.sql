-- ============================================================
-- UX Brief E §5 (ticket E-S5) -- 2026-12-13. Public specialty and society pages (owner decision 6).
-- ONE new function, anonymous-callable and bounded, in the pattern of home_preview / event_preview / sitemap_events:
--
--   public.landing_events(p_kind text, p_key text, p_specialty_raw text[] DEFAULT NULL)
--
-- Returns ONLY: id, conference_name, start_date, end_date, city, country, event_format, event_type, society,
-- schedule_type, location_count, location_sample (ONLY when schedule_type = 'sessions' -- exactly the rule
-- event_preview uses, so a local-centres course never exposes centre towns) and may_be_cancelled (a boolean
-- flag only, never the cancel_notice sentence; same as event_preview / directory_events).
-- Never fees, CPD points, deadlines, venue, URLs or descriptions (owner decision 6: the same rule as the event teaser).
--
--   p_kind = 'society'   : p_key = scraper_sources.society code (exact match, as the directory's ?society= filter).
--   p_kind = 'specialty' : p_key = taxonomy PARENT slug (medconf-website/src/lib/taxonomy/specialties.ts) and
--                          p_specialty_raw = the raw conferences.specialty values that map to that parent.
--     The specialty taxonomy exists ONLY in TypeScript; the directory filters a parent by expanding it to its raw
--     values in TS (directory-query.ts expandSpecialtyFilter -> rawValuesForParent) and passing them to SQL as
--     `specialty IN (...)` / directory_facets(p_specialty_raw text[]) -> `specialty = ANY(p_specialty_raw)`.
--     This function reuses that exact mechanism (the website passes expandSpecialtyFilter([slug])) instead of
--     keeping a second copy of the map in SQL. p_key decides only whether non-clinical events are included
--     (owner decision 1: only on the leadership-management parent).
--
-- Rows: non-archived; dated (start_date NOT NULL); not on-demand (an on-demand row's start_date is an access
-- deadline, not an event date); upcoming or running (start_date >= today OR end_date >= today); starting within the
-- next 12 months (start_date <= today + 12 months); clinical only unless the specialty page is leadership-management
-- (society pages never show non-clinical rows). ORDER BY start_date, id. LIMIT 200.
-- Unknown kind / key, or any input over its cap -> zero rows (never an error).
-- Caps: p_kind one of two words; p_key 1..100 characters (specialty slug ^[a-z][a-z0-9-]{0,63}$);
--       p_specialty_raw 1..400 elements, each 1..200 characters, no NULLs.
--
-- No table, data, policy or grant change on any existing object. Idempotent (CREATE OR REPLACE + REVOKE/GRANT).
-- No BEGIN/COMMIT (the applier wraps). Rollback: 20261213000008_landing_events_rollback.sql.
-- Dry run: dry_run_20261213i_landing_events.sql.
-- ============================================================

SET LOCAL lock_timeout = '10s';

CREATE OR REPLACE FUNCTION public.landing_events(p_kind text, p_key text, p_specialty_raw text[] DEFAULT NULL)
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
GRANT EXECUTE ON FUNCTION public.landing_events(text, text, text[]) TO anon, authenticated;

COMMENT ON FUNCTION public.landing_events(text, text, text[]) IS
  'UX Brief E §5: public specialty/society landing pages. 13 public columns only (names, dates, places, society, format, type, location count/sample, may-be-cancelled flag; no fees, CPD, deadlines), max 200 rows, next 12 months, no on-demand/undated rows, clinical only except the leadership-management parent. Migration 20261213000008.';

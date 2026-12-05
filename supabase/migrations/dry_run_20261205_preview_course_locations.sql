-- GENERATED from 20261205000005_preview_course_locations.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes. Run as the applier / postgres.
-- Covers: pre/post JSON of event_preview (ids 1542, 1536, 1535 + an ordinary live row) and home_preview identical once the
-- new keys are removed; new keys present with the expected values; location_sample only for 'sessions'; grants identical
-- (anon + authenticated EXECUTE, PUBLIC none); function bodies never mention course_centres; SECURITY DEFINER + search_path kept.

BEGIN;

CREATE TEMP TABLE _pc_ids AS
SELECT id FROM (VALUES (1542),(1536),(1535)) v(id)
UNION
SELECT (SELECT id FROM public.conferences WHERE archived = FALSE AND schedule_type IS NULL AND is_non_clinical = FALSE ORDER BY id LIMIT 1);

CREATE TEMP TABLE _pc_before AS
SELECT i.id, public.event_preview(i.id) AS ev FROM _pc_ids i;
CREATE TEMP TABLE _pc_before_home AS SELECT public.home_preview() AS hp;
CREATE TEMP TABLE _pc_before_grants AS
SELECT p.oid::regprocedure::text AS fn,
       has_function_privilege('anon', p.oid, 'EXECUTE') AS a,
       has_function_privilege('authenticated', p.oid, 'EXECUTE') AS au,
       has_function_privilege('public', p.oid, 'EXECUTE') AS pu,
       p.prosecdef AS sd, p.proconfig::text AS cfg
FROM pg_proc p WHERE p.pronamespace = 'public'::regnamespace AND p.proname IN ('home_preview','event_preview');

-- ===== 20261205000005_preview_course_locations.sql =====
-- ============================================================
-- Preview course locations (Resus display ticket D4) -- 2026-12-05
-- event_preview(id) gains schedule_type, location_count and location_sample (sample only for
-- schedule_type='sessions' so a local-centres course never exposes centre towns); home_preview()
-- this_month rows gain schedule_type and location_count. Nothing is read from course_centres.
-- Signature, SECURITY DEFINER, search_path, bounds and grants (anon + authenticated) unchanged.
-- Rollback: 20261205000005_rollback.sql.
-- ============================================================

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

CREATE OR REPLACE FUNCTION public.event_preview(p_id integer)
RETURNS jsonb
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT jsonb_build_object(
    'id', c.id,
    'conference_name', c.conference_name,
    'specialty', c.specialty,
    'event_type', c.event_type,
    'event_format', c.event_format,
    'is_flagship', COALESCE(c.is_flagship, FALSE),
    'is_on_demand', COALESCE(c.is_on_demand, FALSE),
    'start_date', c.start_date,
    'end_date', c.end_date,
    'city', c.city,
    'region', c.region,
    'society', s.society,
    'schedule_type', c.schedule_type,
    'location_count', c.location_count,
    'location_sample', CASE WHEN c.schedule_type = 'sessions' THEN to_jsonb(c.location_sample) END,
    'description_excerpt', NULLIF(left(btrim(regexp_replace(COALESCE(c.description, ''), '\s+', ' ', 'g')), 300), '')
  )
  FROM public.conferences c
  LEFT JOIN public.scraper_sources s ON s.id = c.source_id
  WHERE c.id = p_id AND c.archived = FALSE;
$$;

REVOKE ALL ON FUNCTION public.event_preview(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.event_preview(integer) TO anon, authenticated;


-- ===== ASSERTS =====
DO $$
DECLARE r record; a jsonb; b jsonb; n int;
BEGIN
  -- event_preview: identical once the three new keys are removed
  FOR r IN SELECT id, ev FROM _pc_before LOOP
    a := public.event_preview(r.id);
    IF r.ev IS NULL THEN
      IF a IS NOT NULL THEN RAISE EXCEPTION 'FAIL: event % was NULL before, not after', r.id; END IF;
      CONTINUE;
    END IF;
    IF (a - 'schedule_type' - 'location_count' - 'location_sample') <> r.ev THEN
      RAISE EXCEPTION 'FAIL: event_preview(%) differs beyond the new keys', r.id; END IF;
    IF NOT (a ? 'schedule_type' AND a ? 'location_count' AND a ? 'location_sample') THEN
      RAISE EXCEPTION 'FAIL: event_preview(%) lacks a new key', r.id; END IF;
    IF a ? 'location_regions' OR a ? 'location_region_counts' OR a ? 'centres' THEN
      RAISE EXCEPTION 'FAIL: event_preview(%) exposes centre/region data', r.id; END IF;
  END LOOP;

  -- expected values from the owner's examples
  a := public.event_preview(1542);
  IF a->>'schedule_type' IS DISTINCT FROM 'local_centres' OR (a->>'location_count')::int <> 119 THEN
    RAISE EXCEPTION 'FAIL: 1542 expected local_centres/119, got % / %', a->>'schedule_type', a->>'location_count'; END IF;
  IF jsonb_typeof(a->'location_sample') <> 'null' THEN RAISE EXCEPTION 'FAIL: local_centres row exposes location_sample'; END IF;
  a := public.event_preview(1536);
  IF a->>'schedule_type' IS DISTINCT FROM 'none_published' THEN RAISE EXCEPTION 'FAIL: 1536 expected none_published, got %', a->>'schedule_type'; END IF;
  a := public.event_preview(1535);
  IF a->>'schedule_type' IS DISTINCT FROM 'sessions' OR (a->>'location_count')::int <> 18 THEN
    RAISE EXCEPTION 'FAIL: 1535 expected sessions/18, got % / %', a->>'schedule_type', a->>'location_count'; END IF;
  IF jsonb_typeof(a->'location_sample') <> 'array' OR jsonb_array_length(a->'location_sample') > 3 THEN
    RAISE EXCEPTION 'FAIL: 1535 location_sample not a <=3 array'; END IF;

  -- home_preview: identical once the new this_month keys are removed
  a := public.home_preview();
  b := (SELECT hp FROM _pc_before_home);
  IF (a - 'this_month') <> (b - 'this_month') THEN RAISE EXCEPTION 'FAIL: home_preview counts/lists changed'; END IF;
  IF (SELECT COALESCE(jsonb_agg(e - 'schedule_type' - 'location_count' ORDER BY ord), '[]') FROM jsonb_array_elements(a->'this_month') WITH ORDINALITY t(e, ord))
     <> (b->'this_month') THEN RAISE EXCEPTION 'FAIL: home_preview this_month differs beyond the new keys'; END IF;
  SELECT count(*) INTO n FROM jsonb_array_elements(a->'this_month') e WHERE NOT (e ? 'schedule_type' AND e ? 'location_count');
  IF n <> 0 THEN RAISE EXCEPTION 'FAIL: % this_month rows lack the new keys', n; END IF;

  -- grants / definer / search_path identical
  IF EXISTS (
    SELECT 1 FROM _pc_before_grants g JOIN (
      SELECT p.oid::regprocedure::text AS fn,
             has_function_privilege('anon', p.oid, 'EXECUTE') AS a,
             has_function_privilege('authenticated', p.oid, 'EXECUTE') AS au,
             has_function_privilege('public', p.oid, 'EXECUTE') AS pu,
             p.prosecdef AS sd, p.proconfig::text AS cfg
      FROM pg_proc p WHERE p.pronamespace = 'public'::regnamespace AND p.proname IN ('home_preview','event_preview')) x USING (fn)
    WHERE (g.a, g.au, g.pu, g.sd, g.cfg) IS DISTINCT FROM (x.a, x.au, x.pu, x.sd, x.cfg)) THEN
    RAISE EXCEPTION 'FAIL: grants / security definer / search_path changed'; END IF;
  IF (SELECT count(*) FROM _pc_before_grants) <> 2 THEN RAISE EXCEPTION 'FAIL: expected exactly 2 functions'; END IF;

  -- never reads course_centres
  IF pg_get_functiondef('public.event_preview(integer)'::regprocedure) ILIKE '%course_centres%'
     OR pg_get_functiondef('public.home_preview()'::regprocedure) ILIKE '%course_centres%' THEN
    RAISE EXCEPTION 'FAIL: a preview function mentions course_centres'; END IF;

  RAISE NOTICE 'ALL PREVIEW COURSE-LOCATION CHECKS PASSED';
END $$;

ROLLBACK;

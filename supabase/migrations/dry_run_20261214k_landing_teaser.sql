-- GENERATED from 20261214000020_landing_teaser.sql + its rollback + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes (the migration and rollback texts below are byte-identical
-- to the files).
-- 1. captures the live state (home_preview output, landing_events body/type/grants/comment, the OLD function's row
--    counts and first-10 ids for every society, every raw specialty value and four parent pages);
-- 2. applies the migration and asserts: 13 public columns + total_count; grants as live; landing_window not callable by
--    PUBLIC/anon/authenticated; home_preview existing keys byte-identical; AS ANON for every society and every raw
--    specialty value: <= 10 rows, rows = least(10, total), total = homepage tile count = the old function's row count,
--    first 10 ids = the old first 10; window/clinical/sample rules on every returned row; invalid input -> 0 rows;
-- 3. applies the rollback and asserts the live state is restored exactly; then ROLLBACK.
-- Read-only on rows (no fixture inserts, no temp tables).
-- Run: cd medconf-scraper && ./.venv/bin/python apply_migration.py ../supabase/migrations/dry_run_20261214k_landing_teaser.sql

BEGIN;

-- ---------------------------------------------------------------- capture the live state BEFORE the migration
DO $$
DECLARE
  onc_raw  text[] := ARRAY['Oncology','Clinical Oncology','Surgical Oncology','Gynaecological Oncology','Cardio-Oncology','Biomarker Research','Breast Oncology','Radiation Oncology'];
  card_raw text[] := ARRAY['Cardiology','Cardiovascular Nursing','Acute Heart Failure','Heart Failure','Interventional Cardiology and Cardiovascular Surgery','Preventive Cardiology','e-Cardiology and Digital Health','心血管内科','Vascular Medicine','Arrhythmias and Device Therapy','Cardiology / Transplantation / Endocrinology'];
  med_raw  text[] := ARRAY['General Medicine','General Internal Medicine','Internal Medicine','Acute Medicine','Rheumatology','General','Nephrology','Renal Medicine','General & Internal Medicine'];
  lead_raw text[] := ARRAY['Leadership & Management','Medical Leadership','Faculty & Networking','Finance & Pensions','Risk Management','Medico-Legal','Professionalism & Ethics','Wellbeing','Leadership, Management & Professional Practice'];
BEGIN
  PERFORM set_config('rt4.old_hp', public.home_preview()::text, true);
  PERFORM set_config('rt4.old_hp_src', (SELECT prosrc FROM pg_proc WHERE oid = 'public.home_preview()'::regprocedure), true);
  PERFORM set_config('rt4.old_le_src', (SELECT prosrc FROM pg_proc WHERE oid = 'public.landing_events(text,text,text[])'::regprocedure), true);
  PERFORM set_config('rt4.old_le_result', pg_get_function_result('public.landing_events(text,text,text[])'::regprocedure), true);
  PERFORM set_config('rt4.old_le_comment', obj_description('public.landing_events(text,text,text[])'::regprocedure, 'pg_proc'), true);
  PERFORM set_config('rt4.old_le_acl', (SELECT string_agg(a.grantee::regrole::text || ':' || a.privilege_type, ',' ORDER BY a.grantee::regrole::text)
                                          FROM pg_proc p, aclexplode(p.proacl) a WHERE p.oid = 'public.landing_events(text,text,text[])'::regprocedure), true);
  PERFORM set_config('rt4.old_hp_acl', (SELECT string_agg(a.grantee::regrole::text || ':' || a.privilege_type, ',' ORDER BY a.grantee::regrole::text)
                                          FROM pg_proc p, aclexplode(p.proacl) a WHERE p.oid = 'public.home_preview()'::regprocedure), true);
  -- old function, per society: row count (capped 200) and the first 10 ids in page order
  PERFORM set_config('rt4.old_soc', COALESCE((
    SELECT jsonb_object_agg(x.society, jsonb_build_object(
             'n', (SELECT count(*) FROM public.landing_events('society', x.society)),
             'ids', to_jsonb(ARRAY(SELECT l.id FROM public.landing_events('society', x.society) l ORDER BY l.start_date, l.id LIMIT 10))))
      FROM (SELECT DISTINCT s.society FROM public.scraper_sources s
             WHERE s.society IS NOT NULL AND length(s.society) BETWEEN 1 AND 100) x), '{}'::jsonb)::text, true);
  -- old function, per single raw specialty value (as a one-element list)
  PERFORM set_config('rt4.old_raw', COALESCE((
    SELECT jsonb_object_agg(x.specialty, (SELECT count(*) FROM public.landing_events('specialty', 'medicine-general', ARRAY[x.specialty])))
      FROM (SELECT DISTINCT c.specialty FROM public.conferences c
             WHERE c.archived = FALSE AND c.specialty IS NOT NULL AND length(c.specialty) BETWEEN 1 AND 200) x), '{}'::jsonb)::text, true);
  -- old function, the four parent lists the report uses
  PERFORM set_config('rt4.old_parents', jsonb_build_object(
    'oncology', jsonb_build_object('n', (SELECT count(*) FROM public.landing_events('specialty', 'oncology', onc_raw)),
                 'ids', to_jsonb(ARRAY(SELECT l.id FROM public.landing_events('specialty', 'oncology', onc_raw) l ORDER BY l.start_date, l.id LIMIT 10))),
    'cardiology', jsonb_build_object('n', (SELECT count(*) FROM public.landing_events('specialty', 'cardiology', card_raw)),
                 'ids', to_jsonb(ARRAY(SELECT l.id FROM public.landing_events('specialty', 'cardiology', card_raw) l ORDER BY l.start_date, l.id LIMIT 10))),
    'medicine-general', jsonb_build_object('n', (SELECT count(*) FROM public.landing_events('specialty', 'medicine-general', med_raw)),
                 'ids', to_jsonb(ARRAY(SELECT l.id FROM public.landing_events('specialty', 'medicine-general', med_raw) l ORDER BY l.start_date, l.id LIMIT 10))),
    'leadership-management', jsonb_build_object('n', (SELECT count(*) FROM public.landing_events('specialty', 'leadership-management', lead_raw)),
                 'ids', to_jsonb(ARRAY(SELECT l.id FROM public.landing_events('specialty', 'leadership-management', lead_raw) l ORDER BY l.start_date, l.id LIMIT 10)))
  )::text, true);
END $$;

-- ================================================================ MIGRATION (verbatim)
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

-- ---------------------------------------------------------------- behaviour asserts (read-only on live rows; no fixture writes)
DO $$
DECLARE
  onc_raw  text[] := ARRAY['Oncology','Clinical Oncology','Surgical Oncology','Gynaecological Oncology','Cardio-Oncology','Biomarker Research','Breast Oncology','Radiation Oncology'];
  card_raw text[] := ARRAY['Cardiology','Cardiovascular Nursing','Acute Heart Failure','Heart Failure','Interventional Cardiology and Cardiovascular Surgery','Preventive Cardiology','e-Cardiology and Digital Health','心血管内科','Vascular Medicine','Arrhythmias and Device Therapy','Cardiology / Transplantation / Endocrinology'];
  med_raw  text[] := ARRAY['General Medicine','General Internal Medicine','Internal Medicine','Acute Medicine','Rheumatology','General','Nephrology','Renal Medicine','General & Internal Medicine'];
  lead_raw text[] := ARRAY['Leadership & Management','Medical Leadership','Faculty & Networking','Finance & Pensions','Risk Management','Medico-Legal','Professionalism & Ethics','Wellbeing','Leadership, Management & Professional Practice'];
  old_hp   jsonb := current_setting('rt4.old_hp')::jsonb;
  old_soc  jsonb := current_setting('rt4.old_soc')::jsonb;
  old_raw  jsonb := current_setting('rt4.old_raw')::jsonb;
  old_par  jsonb := current_setting('rt4.old_parents')::jsonb;
  new_hp   jsonb;
  tiles_spec jsonb;   -- raw specialty -> landing count (home_preview.landing_specialties)
  tiles_soc  jsonb;   -- society -> landing count (home_preview.landing_societies)
  socs     text[];
  raws     text[];
  all_raw  text[];
  soc      text;
  r        text;
  pk       text;
  plist    text[];
  n_rows   integer;
  n_tot    integer;
  n_distinct_tot integer;
  ids      integer[];
  n_exp    integer;
  ids_exp  integer[];
  tile     integer;
  old_n    integer;
  n_bad    integer;
  bad_inputs integer := 0;
  soc_checked integer := 0;
  soc_over10 integer := 0;
  raw_checked integer := 0;
  max_rows integer := 0;
  rep      text := '';
  soc_rep  text := '';
BEGIN
  -- 1. shape, security, grants
  IF pg_get_function_result('public.landing_events(text,text,text[])'::regprocedure)
     <> 'TABLE(id integer, conference_name text, start_date date, end_date date, city text, country text, event_format text, event_type text, society text, schedule_type text, location_count integer, location_sample text[], may_be_cancelled boolean, total_count integer)'
    THEN RAISE EXCEPTION 'FAIL: result columns are not the 13 public fields + total_count: %',
         pg_get_function_result('public.landing_events(text,text,text[])'::regprocedure); END IF;
  IF NOT (SELECT p.prosecdef AND p.provolatile = 's' AND p.proconfig @> ARRAY['search_path=public, pg_temp']
            FROM pg_proc p WHERE p.oid = 'public.landing_events(text,text,text[])'::regprocedure)
    THEN RAISE EXCEPTION 'FAIL: landing_events not SECURITY DEFINER / STABLE / pinned search_path'; END IF;
  IF (SELECT string_agg(a.grantee::regrole::text || ':' || a.privilege_type, ',' ORDER BY a.grantee::regrole::text)
        FROM pg_proc p, aclexplode(p.proacl) a WHERE p.oid = 'public.landing_events(text,text,text[])'::regprocedure)
     IS DISTINCT FROM current_setting('rt4.old_le_acl')
    THEN RAISE EXCEPTION 'FAIL: landing_events grants differ from live (%)', current_setting('rt4.old_le_acl'); END IF;
  IF (SELECT string_agg(a.grantee::regrole::text || ':' || a.privilege_type, ',' ORDER BY a.grantee::regrole::text)
        FROM pg_proc p, aclexplode(p.proacl) a WHERE p.oid = 'public.home_preview()'::regprocedure)
     IS DISTINCT FROM current_setting('rt4.old_hp_acl')
    THEN RAISE EXCEPTION 'FAIL: home_preview grants differ from live'; END IF;
  IF has_function_privilege('anon', 'public.landing_window(date,date,boolean)', 'EXECUTE')
     OR has_function_privilege('authenticated', 'public.landing_window(date,date,boolean)', 'EXECUTE')
     OR EXISTS (SELECT 1 FROM pg_proc p, aclexplode(p.proacl) a
                 WHERE p.oid = 'public.landing_window(date,date,boolean)'::regprocedure AND a.grantee = 0)
    THEN RAISE EXCEPTION 'FAIL: landing_window is executable by PUBLIC / anon / authenticated'; END IF;
  IF obj_description('public.landing_events(text,text,text[])'::regprocedure, 'pg_proc') IS NULL
    THEN RAISE EXCEPTION 'FAIL: landing_events lost its comment'; END IF;

  -- 2. home_preview: every existing key byte-identical; two new arrays
  new_hp := public.home_preview();
  IF (new_hp - 'landing_specialties' - 'landing_societies')::text <> old_hp::text
    THEN RAISE EXCEPTION 'FAIL: home_preview existing outputs changed'; END IF;
  IF jsonb_typeof(new_hp->'landing_specialties') <> 'array' OR jsonb_typeof(new_hp->'landing_societies') <> 'array'
    THEN RAISE EXCEPTION 'FAIL: landing_* keys missing'; END IF;
  SELECT COALESCE(jsonb_object_agg(e->>'specialty', (e->>'count')::int), '{}'::jsonb) INTO tiles_spec
    FROM jsonb_array_elements(new_hp->'landing_specialties') e;
  SELECT COALESCE(jsonb_object_agg(e->>'society', (e->>'count')::int), '{}'::jsonb) INTO tiles_soc
    FROM jsonb_array_elements(new_hp->'landing_societies') e;
  IF jsonb_array_length(new_hp->'landing_specialties') >= 400 OR jsonb_array_length(new_hp->'landing_societies') >= 200
    THEN RAISE EXCEPTION 'FAIL: a landing_* array hit its cap, so some tile could be missing a count'; END IF;

  -- lists gathered as the applier (anon cannot read the tables)
  SELECT array_agg(DISTINCT s.society) INTO socs FROM public.scraper_sources s
   WHERE s.society IS NOT NULL AND length(s.society) BETWEEN 1 AND 100;
  SELECT array_agg(DISTINCT c.specialty) INTO raws FROM public.conferences c
   WHERE c.archived = FALSE AND c.specialty IS NOT NULL AND length(c.specialty) BETWEEN 1 AND 200;
  all_raw := raws[1:400];

  -- 3. everything below runs AS ANON (no JWT): the only access is the functions
  PERFORM set_config('request.jwt.claims', '', true);
  SET LOCAL ROLE anon;

  -- 3a. every society page: <= 10 rows, one total on every row, rows = least(10, total), total = tile count,
  --     total = the old function's row count (where the old one was not capped), first 10 ids = the old first 10
  FOREACH soc IN ARRAY COALESCE(socs, '{}') LOOP
    SELECT count(*), COALESCE(max(l.total_count), 0), count(DISTINCT l.total_count),
           array_agg(l.id ORDER BY l.start_date, l.id)
      INTO n_rows, n_tot, n_distinct_tot, ids
      FROM public.landing_events('society', soc) l;
    tile := COALESCE((tiles_soc->>soc)::int, 0);
    old_n := (old_soc->soc->>'n')::int;
    max_rows := GREATEST(max_rows, n_rows);
    IF n_rows > 10 THEN RAISE EXCEPTION 'FAIL: society % returned % rows', soc, n_rows; END IF;
    IF n_rows > 0 AND n_distinct_tot <> 1 THEN RAISE EXCEPTION 'FAIL: society % rows disagree on total_count', soc; END IF;
    IF n_rows <> LEAST(10, n_tot) THEN RAISE EXCEPTION 'FAIL: society % rows % vs total %', soc, n_rows, n_tot; END IF;
    IF n_tot <> tile THEN RAISE EXCEPTION 'FAIL: society % page total % <> homepage tile %', soc, n_tot, tile; END IF;
    IF old_n IS NOT NULL AND old_n < 200 AND old_n <> n_tot THEN
      RAISE EXCEPTION 'FAIL: society % total % <> old row count %', soc, n_tot, old_n; END IF;
    IF old_n IS NOT NULL AND to_jsonb(COALESCE(ids, '{}')) <> old_soc->soc->'ids' THEN
      RAISE EXCEPTION 'FAIL: society % first 10 ids differ from the old function', soc; END IF;
    soc_checked := soc_checked + 1;
    IF n_tot > 10 THEN soc_over10 := soc_over10 + 1; END IF;
    IF soc IN ('RCGP', 'ESMO', 'RCP') THEN
      soc_rep := soc_rep || format('%s total=%s rows=%s tile=%s old=%s; ', soc, n_tot, n_rows, tile, old_n);
    END IF;
  END LOOP;

  -- 3b. every raw specialty value alone: total = its landing_specialties count = the old row count (uncapped)
  FOREACH r IN ARRAY COALESCE(raws, '{}') LOOP
    SELECT count(*), COALESCE(max(l.total_count), 0) INTO n_rows, n_tot
      FROM public.landing_events('specialty', 'medicine-general', ARRAY[r]) l;
    tile := COALESCE((tiles_spec->>r)::int, 0);
    old_n := (old_raw->>r)::int;
    IF n_rows > 10 OR n_rows <> LEAST(10, n_tot) THEN RAISE EXCEPTION 'FAIL: raw % rows % total %', r, n_rows, n_tot; END IF;
    IF n_tot <> tile THEN RAISE EXCEPTION 'FAIL: raw % total % <> landing_specialties %', r, n_tot, tile; END IF;
    IF old_n IS NOT NULL AND old_n < 200 AND old_n <> n_tot THEN RAISE EXCEPTION 'FAIL: raw % total % <> old %', r, n_tot, old_n; END IF;
    raw_checked := raw_checked + 1;
  END LOOP;

  -- 3c. four parent pages with the website's expansion: rows <= 10; tile (sum of landing_specialties over the list)
  --     = page total; leadership-management includes non-clinical rows (no tile: the homepage never shows it)
  FOREACH pk IN ARRAY ARRAY['oncology', 'cardiology', 'medicine-general', 'leadership-management'] LOOP
    plist := CASE pk WHEN 'oncology' THEN onc_raw WHEN 'cardiology' THEN card_raw WHEN 'medicine-general' THEN med_raw ELSE lead_raw END;
    SELECT count(*), COALESCE(max(l.total_count), 0), array_agg(l.id ORDER BY l.start_date, l.id)
      INTO n_rows, n_tot, ids
      FROM public.landing_events('specialty', pk, plist) l;
    SELECT COALESCE(sum((tiles_spec->>x)::int), 0) INTO tile FROM unnest(plist) AS u(x);
    old_n := (old_par->pk->>'n')::int;
    IF n_rows > 10 OR n_rows <> LEAST(10, n_tot) THEN RAISE EXCEPTION 'FAIL: % rows % total %', pk, n_rows, n_tot; END IF;
    IF pk <> 'leadership-management' AND n_tot <> tile THEN RAISE EXCEPTION 'FAIL: % page total % <> tile %', pk, n_tot, tile; END IF;
    IF old_n < 200 AND old_n <> n_tot THEN RAISE EXCEPTION 'FAIL: % total % <> old row count %', pk, n_tot, old_n; END IF;
    IF to_jsonb(COALESCE(ids, '{}')) <> old_par->pk->'ids' THEN RAISE EXCEPTION 'FAIL: % first 10 ids differ from the old function', pk; END IF;
    rep := rep || format('%s total=%s rows=%s tile=%s old=%s; ', pk, n_tot, n_rows,
                         CASE WHEN pk = 'leadership-management' THEN 'n/a' ELSE tile::text END, old_n);
  END LOOP;

  -- 3d. the widest possible list: still at most 10 rows
  SELECT count(*), COALESCE(max(l.total_count), 0) INTO n_rows, n_tot
    FROM public.landing_events('specialty', 'leadership-management', all_raw) l;
  IF n_rows > 10 THEN RAISE EXCEPTION 'FAIL: % rows for the all-raw list', n_rows; END IF;
  rep := rep || format('all-raw list total=%s rows=%s; ', n_tot, n_rows);

  -- 3e. invalid / unknown input -> zero rows, never an error
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('venue', 'RCP'));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events(NULL, 'RCP'));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('society', NULL));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('society', ''));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('society', repeat('a', 101)));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('society', 'NO-SUCH-SOCIETY-RT4'));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('specialty', 'oncology'));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('specialty', 'oncology', '{}'::text[]));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('specialty', 'Oncology!', onc_raw));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('specialty', 'oncology', onc_raw || ARRAY[NULL::text]));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('specialty', 'oncology', onc_raw || repeat('z', 201)));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('specialty', 'oncology', (SELECT array_agg('Oncology'::text) FROM generate_series(1, 401))));
  RESET ROLE;
  IF bad_inputs <> 0 THEN RAISE EXCEPTION 'FAIL: invalid input returned % rows', bad_inputs; END IF;

  -- 4. every row returned obeys the window written out explicitly (independent of landing_window), and no
  --    non-clinical row reaches a clinical page; location_sample only for sessions
  SELECT count(*) INTO n_bad FROM (
      SELECT l.id, FALSE AS lead, l.schedule_type, l.location_sample FROM unnest(socs) s(code), LATERAL public.landing_events('society', s.code) l
      UNION ALL SELECT l.id, FALSE, l.schedule_type, l.location_sample FROM public.landing_events('specialty', 'oncology', onc_raw) l
      UNION ALL SELECT l.id, FALSE, l.schedule_type, l.location_sample FROM public.landing_events('specialty', 'medicine-general', all_raw) l
      UNION ALL SELECT l.id, TRUE, l.schedule_type, l.location_sample FROM public.landing_events('specialty', 'leadership-management', lead_raw) l) x
    JOIN public.conferences c ON c.id = x.id
   WHERE NOT (c.archived = FALSE AND c.start_date IS NOT NULL AND COALESCE(c.is_on_demand, FALSE) = FALSE
              AND (c.start_date >= current_date OR c.end_date >= current_date)
              AND c.start_date <= (current_date + interval '12 months')::date
              AND (x.lead OR c.is_non_clinical = FALSE))
      OR (x.location_sample IS NOT NULL AND x.schedule_type IS DISTINCT FROM 'sessions');
  IF n_bad > 0 THEN RAISE EXCEPTION 'FAIL: % returned rows break the window / clinical / sample rules', n_bad; END IF;

  -- 5. the explicit old WHERE clause and landing_window agree on every live row
  SELECT count(*) INTO n_bad FROM public.conferences c
   WHERE public.landing_window(c.start_date, c.end_date, c.is_on_demand)
         IS DISTINCT FROM COALESCE(c.start_date IS NOT NULL AND COALESCE(c.is_on_demand, FALSE) = FALSE
              AND (c.start_date >= current_date OR c.end_date >= current_date)
              AND c.start_date <= (current_date + interval '12 months')::date, FALSE);
  IF n_bad > 0 THEN RAISE EXCEPTION 'FAIL: landing_window disagrees with the 20261213000008 window on % rows', n_bad; END IF;

  RAISE NOTICE 'RT4 dry run: home_preview existing keys byte-identical; % societies checked (% with > 10), max % rows per page, every society page total = its tile; % raw specialty values checked (page total = landing_specialties count = old count); %',
    soc_checked, soc_over10, max_rows, raw_checked, rep;
  RAISE NOTICE 'RT4 societies: %', soc_rep;
END $$;

-- ================================================================ ROLLBACK (verbatim)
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

-- ---------------------------------------------------------------- rollback check: the rollback restores the live state exactly
DO $$
BEGIN
  IF (SELECT prosrc FROM pg_proc WHERE oid = 'public.landing_events(text,text,text[])'::regprocedure) <> current_setting('rt4.old_le_src')
    THEN RAISE EXCEPTION 'FAIL (rollback): landing_events body differs from live'; END IF;
  IF pg_get_function_result('public.landing_events(text,text,text[])'::regprocedure) <> current_setting('rt4.old_le_result')
    THEN RAISE EXCEPTION 'FAIL (rollback): landing_events result type differs from live'; END IF;
  IF NOT (SELECT p.prosecdef AND p.provolatile = 's' AND p.proconfig @> ARRAY['search_path=public, pg_temp']
            FROM pg_proc p WHERE p.oid = 'public.landing_events(text,text,text[])'::regprocedure)
    THEN RAISE EXCEPTION 'FAIL (rollback): landing_events attributes differ'; END IF;
  IF (SELECT string_agg(a.grantee::regrole::text || ':' || a.privilege_type, ',' ORDER BY a.grantee::regrole::text)
        FROM pg_proc p, aclexplode(p.proacl) a WHERE p.oid = 'public.landing_events(text,text,text[])'::regprocedure)
     IS DISTINCT FROM current_setting('rt4.old_le_acl')
    THEN RAISE EXCEPTION 'FAIL (rollback): landing_events grants differ from live'; END IF;
  IF obj_description('public.landing_events(text,text,text[])'::regprocedure, 'pg_proc') IS DISTINCT FROM current_setting('rt4.old_le_comment')
    THEN RAISE EXCEPTION 'FAIL (rollback): landing_events comment differs'; END IF;
  IF (SELECT prosrc FROM pg_proc WHERE oid = 'public.home_preview()'::regprocedure) <> current_setting('rt4.old_hp_src')
    THEN RAISE EXCEPTION 'FAIL (rollback): home_preview body differs from live'; END IF;
  IF public.home_preview()::text <> current_setting('rt4.old_hp')
    THEN RAISE EXCEPTION 'FAIL (rollback): home_preview output differs from live'; END IF;
  IF (SELECT string_agg(a.grantee::regrole::text || ':' || a.privilege_type, ',' ORDER BY a.grantee::regrole::text)
        FROM pg_proc p, aclexplode(p.proacl) a WHERE p.oid = 'public.home_preview()'::regprocedure)
     IS DISTINCT FROM current_setting('rt4.old_hp_acl')
    THEN RAISE EXCEPTION 'FAIL (rollback): home_preview grants differ'; END IF;
  IF to_regprocedure('public.landing_window(date,date,boolean)') IS NOT NULL
    THEN RAISE EXCEPTION 'FAIL (rollback): landing_window still exists'; END IF;
  IF (SELECT count(*) FROM public.landing_events('society', 'RCP')) <> (current_setting('rt4.old_soc')::jsonb->'RCP'->>'n')::int
    THEN RAISE EXCEPTION 'FAIL (rollback): RCP row count differs from live'; END IF;
  RAISE NOTICE 'RT4 rollback check: landing_events body/type/grants/comment, home_preview body/output/grants restored; landing_window dropped';
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;

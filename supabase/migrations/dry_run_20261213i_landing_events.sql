-- GENERATED from 20261213000008_landing_events.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes (migration text below is byte-identical to the file).
-- READ-ONLY asserts on live rows (no fixture inserts, no temp tables): known rows appear, exactly the 13 public columns,
-- anon + authenticated can execute and PUBLIC cannot, no non-clinical row on a clinical page, cap 200, window rules
-- (live, dated, not on-demand, upcoming/running, starts within 12 months), invalid input -> zero rows.
-- Run: cd medconf-scraper && ./.venv/bin/python apply_migration.py ../supabase/migrations/dry_run_20261213i_landing_events.sql

BEGIN;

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

-- ---------------------------------------------------------------- behaviour asserts (read-only; no fixture writes)
DO $$
DECLARE
  onc_raw  text[] := ARRAY['Oncology','Clinical Oncology','Surgical Oncology','Gynaecological Oncology','Cardio-Oncology','Biomarker Research','Breast Oncology','Radiation Oncology'];
  lead_raw text[] := ARRAY['Leadership & Management','Medical Leadership','Faculty & Networking','Finance & Pensions','Risk Management','Medico-Legal','Professionalism & Ethics','Wellbeing','Leadership, Management & Professional Practice'];
  all_raw  text[];
  socs     text[];
  soc      text;
  k_soc    text;
  k_soc_id integer;
  k_onc_id integer;
  k_lead_nc integer;
  ids_soc  integer[];
  ids_onc  integer[];
  ids_all  integer[];
  ids_lead integer[];
  ids_every_soc integer[] := '{}';
  n        integer;
  n_total_all integer;
  n_bad    integer;
  max_per_soc integer := 0;
  bad_inputs integer := 0;
  n_sample_leak integer;
  n_flag_wrong integer;
  n_count_wrong integer;
BEGIN
  -- 1. shape, security, grants
  IF pg_get_function_result('public.landing_events(text,text,text[])'::regprocedure)
     <> 'TABLE(id integer, conference_name text, start_date date, end_date date, city text, country text, event_format text, event_type text, society text, schedule_type text, location_count integer, location_sample text[], may_be_cancelled boolean)'
    THEN RAISE EXCEPTION 'FAIL: result columns are not exactly the 13 public fields: %',
         pg_get_function_result('public.landing_events(text,text,text[])'::regprocedure); END IF;
  IF NOT (SELECT p.prosecdef AND p.provolatile = 's'
            AND p.proconfig @> ARRAY['search_path=public, pg_temp']
            FROM pg_proc p WHERE p.oid = 'public.landing_events(text,text,text[])'::regprocedure)
    THEN RAISE EXCEPTION 'FAIL: not SECURITY DEFINER / STABLE / pinned search_path'; END IF;
  IF NOT has_function_privilege('anon', 'public.landing_events(text,text,text[])', 'EXECUTE')
     OR NOT has_function_privilege('authenticated', 'public.landing_events(text,text,text[])', 'EXECUTE')
    THEN RAISE EXCEPTION 'FAIL: anon/authenticated cannot execute'; END IF;
  IF EXISTS (SELECT 1 FROM pg_proc p, aclexplode(p.proacl) a
              WHERE p.oid = 'public.landing_events(text,text,text[])'::regprocedure AND a.grantee = 0)
    THEN RAISE EXCEPTION 'FAIL: EXECUTE still granted to PUBLIC'; END IF;

  -- 2. known live rows (read as the applier): the first qualifying row of a society, of oncology, and a
  --    non-clinical leadership row
  SELECT c.id, s.society INTO k_soc_id, k_soc
    FROM public.conferences c JOIN public.scraper_sources s ON s.id = c.source_id
   WHERE c.archived = FALSE AND c.is_non_clinical = FALSE AND COALESCE(c.is_on_demand, FALSE) = FALSE
     AND c.start_date IS NOT NULL AND (c.start_date >= current_date OR c.end_date >= current_date)
     AND c.start_date <= (current_date + interval '12 months')::date AND s.society IS NOT NULL
   ORDER BY c.start_date, c.id LIMIT 1;
  IF k_soc_id IS NULL THEN RAISE EXCEPTION 'FAIL: no live qualifying row to test with'; END IF;
  SELECT c.id INTO k_onc_id
    FROM public.conferences c
   WHERE c.specialty = ANY (onc_raw) AND c.archived = FALSE AND c.is_non_clinical = FALSE
     AND COALESCE(c.is_on_demand, FALSE) = FALSE AND c.start_date IS NOT NULL
     AND (c.start_date >= current_date OR c.end_date >= current_date)
     AND c.start_date <= (current_date + interval '12 months')::date
   ORDER BY c.start_date, c.id LIMIT 1;
  SELECT c.id INTO k_lead_nc
    FROM public.conferences c
   WHERE c.specialty = ANY (lead_raw) AND c.archived = FALSE AND c.is_non_clinical = TRUE
     AND COALESCE(c.is_on_demand, FALSE) = FALSE AND c.start_date IS NOT NULL
     AND (c.start_date >= current_date OR c.end_date >= current_date)
     AND c.start_date <= (current_date + interval '12 months')::date
   ORDER BY c.start_date, c.id LIMIT 1;
  SELECT array_agg(DISTINCT c.specialty) INTO all_raw
    FROM public.conferences c WHERE c.archived = FALSE AND c.specialty IS NOT NULL AND length(c.specialty) BETWEEN 1 AND 200;
  SELECT array_agg(DISTINCT s.society) INTO socs
    FROM public.conferences c JOIN public.scraper_sources s ON s.id = c.source_id
   WHERE c.archived = FALSE AND s.society IS NOT NULL AND length(s.society) BETWEEN 1 AND 100;
  SELECT count(*) INTO n_total_all
    FROM public.conferences c
   WHERE c.specialty = ANY (all_raw) AND c.archived = FALSE AND c.is_non_clinical = FALSE
     AND COALESCE(c.is_on_demand, FALSE) = FALSE AND c.start_date IS NOT NULL
     AND (c.start_date >= current_date OR c.end_date >= current_date)
     AND c.start_date <= (current_date + interval '12 months')::date;

  -- 3. everything below runs AS ANON (no JWT): the only access is the function
  PERFORM set_config('request.jwt.claims', '', true);
  SET LOCAL ROLE anon;
  SELECT array_agg(l.id ORDER BY l.start_date, l.id) INTO ids_soc FROM public.landing_events('society', k_soc) l;
  SELECT array_agg(l.id ORDER BY l.start_date, l.id) INTO ids_onc FROM public.landing_events('specialty', 'oncology', onc_raw) l;
  SELECT array_agg(l.id) INTO ids_all  FROM public.landing_events('specialty', 'medicine-general', all_raw) l;
  SELECT array_agg(l.id) INTO ids_lead FROM public.landing_events('specialty', 'leadership-management', lead_raw) l;
  FOREACH soc IN ARRAY COALESCE(socs, '{}') LOOP
    SELECT count(*) INTO n FROM public.landing_events('society', soc);
    max_per_soc := GREATEST(max_per_soc, n);
    ids_every_soc := ids_every_soc || COALESCE((SELECT array_agg(l.id) FROM public.landing_events('society', soc) l), '{}');
  END LOOP;
  -- invalid / unknown input -> zero rows, never an error
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('venue', k_soc));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events(NULL, k_soc));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('society', NULL));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('society', ''));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('society', repeat('a', 101)));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('society', 'NO-SUCH-SOCIETY-E5'));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('specialty', 'oncology'));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('specialty', 'oncology', '{}'::text[]));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('specialty', 'Oncology!', onc_raw));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('specialty', 'oncology', onc_raw || ARRAY[NULL::text]));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('specialty', 'oncology', onc_raw || repeat('z', 201)));
  bad_inputs := bad_inputs + (SELECT count(*) FROM public.landing_events('specialty', 'oncology', (SELECT array_agg('Oncology'::text) FROM generate_series(1, 401))));
  RESET ROLE;

  -- 4. known rows appear
  IF NOT (k_soc_id = ANY (COALESCE(ids_soc, '{}'))) THEN
    RAISE EXCEPTION 'FAIL: known row % of society % missing from its page', k_soc_id, k_soc; END IF;
  IF k_onc_id IS NOT NULL AND NOT (k_onc_id = ANY (COALESCE(ids_onc, '{}'))) THEN
    RAISE EXCEPTION 'FAIL: known oncology row % missing', k_onc_id; END IF;
  IF k_lead_nc IS NOT NULL AND NOT (k_lead_nc = ANY (COALESCE(ids_lead, '{}'))) THEN
    RAISE EXCEPTION 'FAIL: non-clinical leadership row % missing from the leadership-management page', k_lead_nc; END IF;

  -- 5. cap 200 (and exactly 200 when more qualify)
  IF cardinality(COALESCE(ids_all, '{}')) > 200 OR max_per_soc > 200 THEN
    RAISE EXCEPTION 'FAIL: more than 200 rows'; END IF;
  IF n_total_all > 200 AND cardinality(ids_all) <> 200 THEN
    RAISE EXCEPTION 'FAIL: % qualify but % returned (expected 200)', n_total_all, cardinality(ids_all); END IF;

  -- 6. no non-clinical row on any clinical page (every society page, oncology, the all-specialty page)
  SELECT count(*) INTO n_bad FROM public.conferences c
   WHERE c.id = ANY (COALESCE(ids_every_soc, '{}') || COALESCE(ids_onc, '{}') || COALESCE(ids_all, '{}'))
     AND c.is_non_clinical = TRUE;
  IF n_bad > 0 THEN RAISE EXCEPTION 'FAIL: % non-clinical rows on clinical pages', n_bad; END IF;

  -- 7. every returned row obeys the window: live, dated, not on-demand, upcoming/running, starts within 12 months
  SELECT count(*) INTO n_bad FROM public.conferences c
   WHERE c.id = ANY (COALESCE(ids_every_soc, '{}') || COALESCE(ids_onc, '{}') || COALESCE(ids_all, '{}') || COALESCE(ids_lead, '{}'))
     AND NOT (c.archived = FALSE AND c.start_date IS NOT NULL AND COALESCE(c.is_on_demand, FALSE) = FALSE
              AND (c.start_date >= current_date OR c.end_date >= current_date)
              AND c.start_date <= (current_date + interval '12 months')::date);
  IF n_bad > 0 THEN RAISE EXCEPTION 'FAIL: % rows outside the window / archived / undated / on-demand', n_bad; END IF;

  -- 7b. location_sample is NULL unless schedule_type = 'sessions' (the event_preview rule); may_be_cancelled is a
  --     non-null boolean that equals (cancel_notice IS NOT NULL); location_count is the stored count.
  SET LOCAL ROLE anon;
  SELECT count(*) INTO n_sample_leak FROM (
    SELECT l.* FROM public.landing_events('specialty', 'medicine-general', all_raw) l
    UNION ALL SELECT l.* FROM public.landing_events('specialty', 'leadership-management', lead_raw) l
    UNION ALL SELECT l.* FROM public.landing_events('society', k_soc) l) x
   WHERE x.location_sample IS NOT NULL AND x.schedule_type IS DISTINCT FROM 'sessions';
  SELECT count(*) INTO n_flag_wrong FROM (
    SELECT l.* FROM public.landing_events('specialty', 'medicine-general', all_raw) l
    UNION ALL SELECT l.* FROM public.landing_events('specialty', 'leadership-management', lead_raw) l
    UNION ALL SELECT l.* FROM public.landing_events('society', k_soc) l) x
   WHERE x.may_be_cancelled IS NULL;
  RESET ROLE;
  IF n_sample_leak > 0 THEN RAISE EXCEPTION 'FAIL: % rows expose location_sample without schedule_type = sessions', n_sample_leak; END IF;
  IF n_flag_wrong > 0 THEN RAISE EXCEPTION 'FAIL: % rows with a NULL may_be_cancelled', n_flag_wrong; END IF;
  SELECT count(*) INTO n_flag_wrong
    FROM public.landing_events('specialty', 'medicine-general', all_raw) l JOIN public.conferences c ON c.id = l.id
   WHERE l.may_be_cancelled IS DISTINCT FROM (c.cancel_notice IS NOT NULL);
  SELECT count(*) INTO n_count_wrong
    FROM public.landing_events('specialty', 'medicine-general', all_raw) l JOIN public.conferences c ON c.id = l.id
   WHERE l.location_count IS DISTINCT FROM c.location_count OR l.schedule_type IS DISTINCT FROM c.schedule_type;
  IF n_flag_wrong > 0 OR n_count_wrong > 0 THEN RAISE EXCEPTION 'FAIL: flag/count mismatch (% / %)', n_flag_wrong, n_count_wrong; END IF;

  -- 8. bad input
  IF bad_inputs <> 0 THEN RAISE EXCEPTION 'FAIL: invalid input returned % rows', bad_inputs; END IF;

  RAISE NOTICE 'E5 dry run: society % -> % rows (known row % present); oncology -> % rows; all-specialty page -> % of % qualifying (cap 200); leadership -> % rows (non-clinical row %); % societies checked, max % per page; 12 bad inputs -> 0 rows',
    k_soc, cardinality(COALESCE(ids_soc, '{}')), k_soc_id, cardinality(COALESCE(ids_onc, '{}')),
    cardinality(COALESCE(ids_all, '{}')), n_total_all, cardinality(COALESCE(ids_lead, '{}')), COALESCE(k_lead_nc::text, 'none live'),
    cardinality(COALESCE(socs, '{}')), max_per_soc;
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;

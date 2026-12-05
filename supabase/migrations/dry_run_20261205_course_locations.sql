-- GENERATED from 20261205000004_course_locations.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes.
-- Run as a role that can read every table and switch to anon / authenticated (the applier / postgres).
-- Synthetic conferences (name prefix 'Zzrdisp', specialty 'ZZ RDISP') are inserted INSIDE this transaction.
-- Covers: live facet baseline captured before and equal after (all new columns NULL), anon function
-- definitions unchanged (md5 before / after), region filter by location_regions and by region, region facet
-- counts each course once per region, no null region keys, anon / authenticated cannot touch course_centres
-- or the view / facets, CHECK constraint, ON DELETE CASCADE, signatures and grants unchanged.

BEGIN;

-- ===== BEFORE (captured before the migration) =====
CREATE TEMP TABLE _rdisp_before AS
SELECT
  public.directory_facets() AS facets,
  (SELECT count(*) FROM public.directory_events) AS n_events,
  md5(pg_get_functiondef('public.home_preview()'::regprocedure)) AS m_home,
  md5(pg_get_functiondef('public.event_preview(integer)'::regprocedure)) AS m_event,
  md5(pg_get_functiondef('public.sitemap_events()'::regprocedure)) AS m_sitemap,
  has_function_privilege('anon','public.home_preview()','EXECUTE') AS a_home,
  has_function_privilege('anon','public.event_preview(integer)','EXECUTE') AS a_event,
  has_function_privilege('anon','public.sitemap_events()','EXECUTE') AS a_sitemap,
  has_table_privilege('anon','public.directory_events','SELECT') AS a_view;

-- ===== 20261205000004_course_locations.sql =====
-- ============================================================
-- Course locations (Resus display ticket D1) -- 2026-12-05
--   1. conferences: schedule_type ('sessions' | 'local_centres' | 'none_published', NULL = ordinary event),
--      location_count (distinct future-session cities, or the number of centres), location_regions
--      (canonical regions of the future sessions / centres), location_sample (up to 3 most frequent
--      towns), location_region_counts ({region: n}). All nullable, no default: nothing changes for
--      existing rows until the scraper fills them.
--   2. public.course_centres: one row per local course centre of a 'local_centres' course, town / region /
--      country ONLY. Service-role only: RLS on, no policy, all privileges revoked from PUBLIC / anon /
--      authenticated. NO centre name, organiser, email or phone column, by design (owner decision).
--   3. directory_events: the five columns appended. directory_facets (17 parameters) and
--      directory_relevance_ids (19 parameters): same signatures and grants; the region filter becomes
--      "region = ANY(p_region) OR location_regions && p_region", and the region facet counts each course
--      once per region it covers.
-- Access: anon unchanged. home_preview(), event_preview(), sitemap_events() are NOT touched.
-- No BEGIN/COMMIT (the applier wraps). Rollback: 20261205000004_rollback.sql.
-- Checks: 20261205000004_checks.txt.
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- ------------------------------------------------------------
-- 1. conferences columns
-- ------------------------------------------------------------
ALTER TABLE public.conferences
  ADD COLUMN IF NOT EXISTS schedule_type          text,
  ADD COLUMN IF NOT EXISTS location_count         integer,
  ADD COLUMN IF NOT EXISTS location_regions       text[],
  ADD COLUMN IF NOT EXISTS location_sample        text[],
  ADD COLUMN IF NOT EXISTS location_region_counts jsonb;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint
                 WHERE conname = 'conferences_schedule_type_check'
                   AND conrelid = 'public.conferences'::regclass) THEN
    ALTER TABLE public.conferences
      ADD CONSTRAINT conferences_schedule_type_check
      CHECK (schedule_type IS NULL OR schedule_type IN ('sessions','local_centres','none_published'));
  END IF;
END $$;

-- ------------------------------------------------------------
-- 2. course_centres (service-role only)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.course_centres (
  id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
  course_id   integer     NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  town        text,
  region      text,
  country     text,
  created_at  timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_course_centres_course ON public.course_centres (course_id);
ALTER TABLE public.course_centres ENABLE ROW LEVEL SECURITY;   -- and no policy: clients see nothing
REVOKE ALL ON TABLE public.course_centres FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.course_centres TO service_role;

-- ------------------------------------------------------------
-- 3. directory view + facets + relevance (text of 20261205000000 with the region changes)
-- ------------------------------------------------------------
-- A view can only gain columns at the end through CREATE OR REPLACE; the two functions are dropped and
-- recreated with the same signatures so their grants are restated below.

-- ------------------------------------------------------------
-- 5a. directory_events view (+ next_early_bird_deadline)
-- ------------------------------------------------------------
-- price_from / price_currency / price_from_currency: the displayed "from" price, unchanged: the
-- lowest raw tier amount and the currency of that tier (ties on amount: alphabetical currency, so the
-- result is deterministic; before this it was arbitrary).
-- price_from_gbp: MIN over the event's tiers of amount * fx_rates.rate_to_gbp (tiers whose currency
-- has no rate are ignored); NULL when no tier is convertible.
-- price_band: 'unknown' when there is no priced tier; 'free' when the lowest raw tier amount is 0
-- (any currency, same order as price_bands.py); 'unknown' when no tier is convertible; else per GBP:
-- < 100 under-100, < 300 100-300, < 500 300-500, otherwise over-500.
-- place_scope: online | uk | international | unknown (unknown = no country yet, never guessed).
-- deadline_sort_key: abstract_deadline while abstracts are open and the deadline has not passed.
CREATE OR REPLACE VIEW public.directory_events
  WITH (security_invoker = true)
AS
SELECT
  c.id,
  c.conference_name,
  c.specialty,
  c.event_type,
  c.start_date,
  c.end_date,
  c.start_time,
  c.venue_name,
  c.city,
  c.region,
  c.event_format,
  c.is_sold_out,
  c.cpd_accredited,
  c.cpd_points,
  c.abstract_open,
  c.abstract_deadline,
  c.abstract_deadline_note,
  c.organiser_url,
  c.booking_url,
  c.source_url,
  c.description,
  c.is_on_demand,
  c.on_demand_original_date,
  c.is_flagship,
  c.created_at,
  c.updated_at,
  c.source_id,
  s.society,
  s.source_name AS source_short_name,
  p.price_from,
  p.price_currency,
  CASE
    WHEN c.event_format = 'online' THEN 'unknown'
    WHEN c.region ~* '(england|scotland|wales|northern ireland|^uk$)' THEN 'uk'
    WHEN c.city ~* '^(london|glasgow|edinburgh|liverpool|manchester|birmingham|cardiff|sheffield|belfast|leeds|bristol)$' THEN 'uk'
    WHEN c.region IS NULL AND c.city IS NULL THEN 'unknown'
    ELSE 'international'
  END AS country_guess,
  c.search_vector,
  -- appended by 20261204000004 ------------------------------------------------
  c.is_non_clinical,
  c.country,
  CASE
    WHEN c.event_format = 'online' THEN 'online'
    WHEN c.country = 'United Kingdom' THEN 'uk'
    WHEN c.country IS NOT NULL THEN 'international'
    ELSE 'unknown'
  END AS place_scope,
  g.price_from_gbp,
  p.price_currency AS price_from_currency,
  CASE
    WHEN p.price_from IS NULL THEN 'unknown'
    WHEN p.price_from = 0 THEN 'free'
    WHEN g.price_from_gbp IS NULL THEN 'unknown'
    WHEN g.price_from_gbp < 100 THEN 'under-100'
    WHEN g.price_from_gbp < 300 THEN '100-300'
    WHEN g.price_from_gbp < 500 THEN '300-500'
    ELSE 'over-500'
  END AS price_band,
  CASE
    WHEN c.abstract_open IS TRUE AND c.abstract_deadline >= current_date THEN c.abstract_deadline
    ELSE NULL
  END AS deadline_sort_key,
  -- appended by 20261205000000 ------------------------------------------------
  eb.next_early_bird_deadline,
  -- appended by 20261205000004 ------------------------------------------------
  c.schedule_type,
  c.location_count,
  c.location_regions,
  c.location_sample,
  c.location_region_counts
FROM public.conferences c
LEFT JOIN public.scraper_sources s ON s.id = c.source_id
LEFT JOIN LATERAL (
  SELECT
    MIN(pt.price_gbp) AS price_from,
    (array_agg(pt.currency ORDER BY pt.price_gbp ASC, pt.currency ASC))[1] AS price_currency
  FROM public.pricing_tiers pt
  WHERE pt.conference_id = c.id
) p ON true
LEFT JOIN LATERAL (
  SELECT MIN(pt.price_gbp * fx.rate_to_gbp) AS price_from_gbp
  FROM public.pricing_tiers pt
  JOIN public.fx_rates fx ON fx.currency = pt.currency
  WHERE pt.conference_id = c.id
) g ON true
LEFT JOIN LATERAL (
  SELECT MIN(pt.early_bird_deadline) AS next_early_bird_deadline
  FROM public.pricing_tiers pt
  WHERE pt.conference_id = c.id AND pt.early_bird_deadline >= current_date
) eb ON true
WHERE c.archived = FALSE;

-- Posture as today: signed-in users read the view, anon nothing (CREATE OR REPLACE keeps the grants;
-- restated so a re-apply on a drifted database lands on the same posture).
REVOKE SELECT ON public.directory_events FROM PUBLIC, anon;
GRANT SELECT ON public.directory_events TO authenticated;

-- ------------------------------------------------------------
-- 5b. directory_facets (+ p_early_bird_soon, facet key early_bird_soon)
-- ------------------------------------------------------------
-- Old signature dropped first: two overloads sharing a name make PostgREST named-argument calls ambiguous.
DROP FUNCTION IF EXISTS public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean
);
DROP FUNCTION IF EXISTS public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text
);

-- Standard faceting as before: each facet applies every active filter except its own. Legacy
-- behaviour kept exactly: the legacy p_price filter is NOT applied to the region / country /
-- society / priceBucket / band facets; priceBucket and band ignore p_band too (they are price facets).
-- p_non_clinical: false (default) hides non-clinical events everywhere; true = no filter.
-- p_scope: uk | international | online (place_scope). p_country (legacy) still filters country_guess.
-- p_country_name: canonical country names (conferences.country). p_band: price_band value.
-- p_specialty_raw stays in the base set exactly as before.
-- Region (20261205000004): a course matches a region when its own region is in p_region OR any of its
-- location_regions is (multi-location courses carry region NULL). The region facet counts each course
-- once per region it covers (distinct ids; own region plus location_regions; 'unspecified' when none).
CREATE OR REPLACE FUNCTION public.directory_facets(
  p_q text DEFAULT NULL,
  p_date_from date DEFAULT NULL,
  p_date_to date DEFAULT NULL,
  p_format text[] DEFAULT NULL,
  p_type text[] DEFAULT NULL,
  p_specialty_raw text[] DEFAULT NULL,
  p_region text[] DEFAULT NULL,
  p_country text DEFAULT NULL,
  p_price text DEFAULT NULL,
  p_society text[] DEFAULT NULL,
  p_cpd boolean DEFAULT NULL,
  p_abstracts_open boolean DEFAULT NULL,
  p_non_clinical boolean DEFAULT false,
  p_scope text DEFAULT NULL,
  p_country_name text[] DEFAULT NULL,
  p_band text DEFAULT NULL,
  p_early_bird_soon boolean DEFAULT false
)
RETURNS jsonb
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public, pg_catalog
AS $$
  WITH f AS (
    SELECT d.*,
      (p_format IS NULL OR d.event_format = ANY(p_format)) AS ok_format,
      (p_type IS NULL OR d.event_type = ANY(p_type)) AS ok_type,
      (p_region IS NULL OR d.region = ANY(p_region) OR d.location_regions && p_region) AS ok_region,
      (p_country IS NULL OR d.country_guess = p_country) AS ok_country,
      (p_society IS NULL OR d.society = ANY(p_society)) AS ok_society,
      (p_cpd IS NULL OR d.cpd_accredited = p_cpd) AS ok_cpd,
      (
        p_price IS NULL OR p_price = 'any'
        OR (p_price = 'free' AND d.price_from = 0)
        OR (p_price = 'under-100' AND d.price_from IS NOT NULL AND d.price_from < 100)
        OR (p_price = 'under-300' AND d.price_from IS NOT NULL AND d.price_from < 300)
      ) AS ok_price,
      (p_scope IS NULL OR d.place_scope = p_scope) AS ok_scope,
      (p_country_name IS NULL OR d.country = ANY(p_country_name)) AS ok_cname,
      (p_band IS NULL OR d.price_band = p_band) AS ok_band,
      (p_non_clinical IS TRUE OR d.is_non_clinical = FALSE) AS ok_nc,
      (p_early_bird_soon IS NOT TRUE
        OR d.next_early_bird_deadline BETWEEN current_date AND current_date + 14) AS ok_eb
    FROM public.directory_events d
    WHERE (p_q IS NULL OR p_q = '' OR d.search_vector @@ websearch_to_tsquery('english', p_q))
      AND (p_date_from IS NULL OR d.start_date >= p_date_from)
      AND (p_date_to IS NULL OR d.start_date <= p_date_to)
      AND (p_specialty_raw IS NULL OR d.specialty = ANY(p_specialty_raw))
      AND (p_abstracts_open IS NULL OR d.abstract_open = p_abstracts_open)
  ),
  by_format AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT coalesce(event_format, 'unspecified') AS k, count(*) AS cnt FROM f
      WHERE ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  by_type AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT event_type AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  by_region AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT r AS k, count(DISTINCT f.id) AS cnt FROM f
      CROSS JOIN LATERAL unnest(coalesce(
        nullif(array_remove(coalesce(f.location_regions, '{}'::text[]) || ARRAY[f.region], NULL), '{}'::text[]),
        ARRAY['unspecified'])) AS r
      WHERE ok_format AND ok_type AND ok_country AND ok_society AND ok_cpd
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY r) x
  ),
  by_country AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT country_guess AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_society AND ok_cpd
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  by_society AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT coalesce(society, 'unspecified') AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_cpd
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  by_price_bucket AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT
        CASE
          WHEN price_from IS NULL THEN 'unknown'
          WHEN price_from = 0 THEN 'free'
          WHEN price_from < 100 THEN 'under-100'
          WHEN price_from < 300 THEN 'under-300'
          ELSE 'over-300'
        END AS k,
        count(*) AS cnt
      FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd
        AND ok_scope AND ok_cname AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  by_cpd AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT coalesce(cpd_accredited, FALSE)::text AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_price
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  by_specialty_raw AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT coalesce(specialty, 'unspecified') AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  -- new facets ---------------------------------------------------------
  by_scope AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT place_scope AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  -- International countries only, the 60 largest (ties: alphabetical).
  by_country_name AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT country AS k, count(*) AS cnt FROM f
      WHERE place_scope = 'international' AND country IS NOT NULL
        AND ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_scope AND ok_band AND ok_nc AND ok_eb
      GROUP BY country
      ORDER BY count(*) DESC, country ASC
      LIMIT 60) x
  ),
  by_band AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT price_band AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd
        AND ok_scope AND ok_cname AND ok_nc AND ok_eb
      GROUP BY 1) x
  ),
  -- Non-clinical events matching every OTHER active filter (label of the toggle).
  nc_count AS (
    SELECT count(*) AS n FROM f
    WHERE is_non_clinical
      AND ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
      AND ok_scope AND ok_cname AND ok_band AND ok_eb
  ),
  -- Distinct societies over the base set (query, dates, specialty, abstracts) honouring only the
  -- non-clinical switch: with default parameters this is the number of societies that have events.
  societies_live AS (
    SELECT count(DISTINCT society) AS n FROM f
    WHERE ok_nc AND society IS NOT NULL AND society <> ''
  ),
  -- Events whose next early-bird deadline falls in the next 14 days, honouring every OTHER active
  -- filter (the label of the "Early bird ending soon" chip); ok_eb itself is not applied here.
  early_bird_soon AS (
    SELECT count(*) AS n FROM f
    WHERE next_early_bird_deadline BETWEEN current_date AND current_date + 14
      AND ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
      AND ok_scope AND ok_cname AND ok_band AND ok_nc
  )
  SELECT jsonb_build_object(
    'format', (SELECT j FROM by_format),
    'type', (SELECT j FROM by_type),
    'region', (SELECT j FROM by_region),
    'country', (SELECT j FROM by_country),
    'society', (SELECT j FROM by_society),
    'priceBucket', (SELECT j FROM by_price_bucket),
    'cpd', (SELECT j FROM by_cpd),
    'specialtyRaw', (SELECT j FROM by_specialty_raw),
    'non_clinical', (SELECT n FROM nc_count),
    'scope', (SELECT j FROM by_scope),
    'country_name', (SELECT j FROM by_country_name),
    'band', (SELECT j FROM by_band),
    'societies_live', (SELECT n FROM societies_live),
    'early_bird_soon', (SELECT n FROM early_bird_soon)
  );
$$;

REVOKE ALL ON FUNCTION public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, boolean
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, boolean
) TO authenticated, service_role;

-- ------------------------------------------------------------
-- 3. directory_relevance_ids (+ p_early_bird_soon): ids of one page, best match first
-- ------------------------------------------------------------
-- Same filters as directory_facets (every one applied). Ordered by relevance: a hit in the event's
-- own name counts first (+1, so "ESMO" lists the ESMO congresses before a society page that merely
-- mentions ESMO), then ts_rank on search_vector, then the soonest start date, then id.
-- `total` is the number of matching rows (same on every returned row). Blank query = no rows.
-- p_limit is clamped to 0..200.
DROP FUNCTION IF EXISTS public.directory_relevance_ids(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, integer, integer
);

CREATE OR REPLACE FUNCTION public.directory_relevance_ids(
  p_q text,
  p_date_from date DEFAULT NULL,
  p_date_to date DEFAULT NULL,
  p_format text[] DEFAULT NULL,
  p_type text[] DEFAULT NULL,
  p_specialty_raw text[] DEFAULT NULL,
  p_region text[] DEFAULT NULL,
  p_country text DEFAULT NULL,
  p_price text DEFAULT NULL,
  p_society text[] DEFAULT NULL,
  p_cpd boolean DEFAULT NULL,
  p_abstracts_open boolean DEFAULT NULL,
  p_non_clinical boolean DEFAULT false,
  p_scope text DEFAULT NULL,
  p_country_name text[] DEFAULT NULL,
  p_band text DEFAULT NULL,
  p_limit integer DEFAULT 30,
  p_offset integer DEFAULT 0,
  p_early_bird_soon boolean DEFAULT false
)
RETURNS TABLE(id integer, total bigint)
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = public, pg_catalog
AS $$
  WITH q AS (
    SELECT websearch_to_tsquery('english', p_q) AS tsq
    WHERE btrim(coalesce(p_q, '')) <> ''
  ),
  hits AS (
    SELECT d.id AS hit_id, d.start_date AS hit_start,
           ts_rank(d.search_vector, q.tsq)
             + CASE WHEN to_tsvector('english', coalesce(d.conference_name, '')) @@ q.tsq THEN 1 ELSE 0 END AS score
    FROM public.directory_events d
    CROSS JOIN q
    WHERE d.search_vector @@ q.tsq
      AND (p_date_from IS NULL OR d.start_date >= p_date_from)
      AND (p_date_to IS NULL OR d.start_date <= p_date_to)
      AND (p_specialty_raw IS NULL OR d.specialty = ANY(p_specialty_raw))
      AND (p_abstracts_open IS NULL OR d.abstract_open = p_abstracts_open)
      AND (p_format IS NULL OR d.event_format = ANY(p_format))
      AND (p_type IS NULL OR d.event_type = ANY(p_type))
      AND (p_region IS NULL OR d.region = ANY(p_region) OR d.location_regions && p_region)
      AND (p_country IS NULL OR d.country_guess = p_country)
      AND (p_society IS NULL OR d.society = ANY(p_society))
      AND (p_cpd IS NULL OR d.cpd_accredited = p_cpd)
      AND (
        p_price IS NULL OR p_price = 'any'
        OR (p_price = 'free' AND d.price_from = 0)
        OR (p_price = 'under-100' AND d.price_from IS NOT NULL AND d.price_from < 100)
        OR (p_price = 'under-300' AND d.price_from IS NOT NULL AND d.price_from < 300)
      )
      AND (p_scope IS NULL OR d.place_scope = p_scope)
      AND (p_country_name IS NULL OR d.country = ANY(p_country_name))
      AND (p_band IS NULL OR d.price_band = p_band)
      AND (p_non_clinical IS TRUE OR d.is_non_clinical = FALSE)
      AND (p_early_bird_soon IS NOT TRUE
           OR d.next_early_bird_deadline BETWEEN current_date AND current_date + 14)
  )
  SELECT hit_id AS id, count(*) OVER () AS total
  FROM hits
  ORDER BY score DESC, hit_start ASC NULLS LAST, hit_id ASC
  LIMIT LEAST(GREATEST(coalesce(p_limit, 30), 0), 200)
  OFFSET GREATEST(coalesce(p_offset, 0), 0);
$$;

REVOKE ALL ON FUNCTION public.directory_relevance_ids(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, integer, integer, boolean
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.directory_relevance_ids(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, integer, integer, boolean
) TO authenticated, service_role;

-- ===== asserts: nothing moved for existing data =====
DO $$
DECLARE b record;
BEGIN
  SELECT * INTO b FROM _rdisp_before;
  IF public.directory_facets() IS DISTINCT FROM b.facets THEN
    RAISE EXCEPTION 'baseline FAIL: unfiltered facets changed after the migration';
  END IF;
  IF (SELECT count(*) FROM public.directory_events) <> b.n_events THEN
    RAISE EXCEPTION 'baseline FAIL: directory_events row count changed';
  END IF;
  IF md5(pg_get_functiondef('public.home_preview()'::regprocedure)) <> b.m_home
     OR md5(pg_get_functiondef('public.event_preview(integer)'::regprocedure)) <> b.m_event
     OR md5(pg_get_functiondef('public.sitemap_events()'::regprocedure)) <> b.m_sitemap
    THEN RAISE EXCEPTION 'anon FAIL: an anon function definition changed'; END IF;
  IF has_function_privilege('anon','public.home_preview()','EXECUTE') <> b.a_home
     OR has_function_privilege('anon','public.event_preview(integer)','EXECUTE') <> b.a_event
     OR has_function_privilege('anon','public.sitemap_events()','EXECUTE') <> b.a_sitemap
     OR has_table_privilege('anon','public.directory_events','SELECT') <> b.a_view
    THEN RAISE EXCEPTION 'anon FAIL: an anon grant changed'; END IF;
  -- signatures / grants of the two functions
  IF (SELECT count(*) FROM pg_proc WHERE proname='directory_facets' AND pronamespace='public'::regnamespace) <> 1
     OR (SELECT pronargs FROM pg_proc WHERE proname='directory_facets' AND pronamespace='public'::regnamespace) <> 17
     OR (SELECT count(*) FROM pg_proc WHERE proname='directory_relevance_ids' AND pronamespace='public'::regnamespace) <> 1
     OR (SELECT pronargs FROM pg_proc WHERE proname='directory_relevance_ids' AND pronamespace='public'::regnamespace) <> 19
    THEN RAISE EXCEPTION 'signature FAIL: facets must have one 17-parameter overload, relevance one 19-parameter overload'; END IF;
  IF has_function_privilege('anon', (SELECT oid FROM pg_proc WHERE proname='directory_facets' AND pronamespace='public'::regnamespace), 'EXECUTE')
     OR has_function_privilege('anon', (SELECT oid FROM pg_proc WHERE proname='directory_relevance_ids' AND pronamespace='public'::regnamespace), 'EXECUTE')
     OR NOT has_function_privilege('authenticated', (SELECT oid FROM pg_proc WHERE proname='directory_facets' AND pronamespace='public'::regnamespace), 'EXECUTE')
     OR NOT has_function_privilege('authenticated', (SELECT oid FROM pg_proc WHERE proname='directory_relevance_ids' AND pronamespace='public'::regnamespace), 'EXECUTE')
     OR NOT has_function_privilege('service_role', (SELECT oid FROM pg_proc WHERE proname='directory_facets' AND pronamespace='public'::regnamespace), 'EXECUTE')
    THEN RAISE EXCEPTION 'grant FAIL: facets / relevance grants differ from before'; END IF;
END $$;

-- ===== synthetic courses =====
INSERT INTO public.conferences
  (conference_name, source_url, specialty, event_type, start_date, region, event_format, schedule_type,
   location_count, location_regions, location_sample, location_region_counts, archived)
VALUES
  -- A: many locations, own region NULL
  ('Zzrdisp A multi-location', 'https://example.invalid/rdisp/a', 'ZZ RDISP', 'course', current_date + 30, NULL, 'in_person', 'sessions',
   5, ARRAY['London','Scotland'], ARRAY['London','Glasgow','Edinburgh'], '{"London":3,"Scotland":2}'::jsonb, FALSE),
  -- B: ordinary single-region course
  ('Zzrdisp B north west', 'https://example.invalid/rdisp/b', 'ZZ RDISP', 'course', current_date + 31, 'North West', 'in_person', NULL,
   NULL, NULL, NULL, NULL, FALSE),
  -- C: own region also listed in location_regions (must count once in London)
  ('Zzrdisp C london twice', 'https://example.invalid/rdisp/c', 'ZZ RDISP', 'course', current_date + 32, 'London', 'in_person', 'sessions',
   1, ARRAY['London'], ARRAY['London'], '{"London":1}'::jsonb, FALSE),
  -- D: no region anywhere
  ('Zzrdisp D nowhere', 'https://example.invalid/rdisp/d', 'ZZ RDISP', 'course', current_date + 33, NULL, 'in_person', NULL,
   NULL, NULL, NULL, NULL, FALSE),
  -- E: local centres, region NULL, empty-array edge (must behave like NULL, not vanish from the facet)
  ('Zzrdisp E empty array', 'https://example.invalid/rdisp/e', 'ZZ RDISP', 'course', current_date + 34, NULL, 'in_person', 'local_centres',
   0, ARRAY[]::text[], ARRAY[]::text[], '{}'::jsonb, FALSE);

DO $$
DECLARE
  j jsonb;
  ids int[];
  n int;
  caught boolean;
BEGIN
  -- CHECK constraint
  caught := FALSE;
  BEGIN
    UPDATE public.conferences SET schedule_type = 'bogus' WHERE source_url = 'https://example.invalid/rdisp/b';
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'check FAIL: schedule_type accepted a bad value'; END IF;

  -- region facet over the synthetic set only: each course once per region it covers
  j := public.directory_facets(p_specialty_raw => ARRAY['ZZ RDISP'])->'region';
  IF (j->>'London')::int <> 2 THEN RAISE EXCEPTION 'facet FAIL: London expected 2 (A and C once each), got %', j; END IF;
  IF (j->>'Scotland')::int <> 1 THEN RAISE EXCEPTION 'facet FAIL: Scotland expected 1, got %', j; END IF;
  IF (j->>'North West')::int <> 1 THEN RAISE EXCEPTION 'facet FAIL: North West expected 1, got %', j; END IF;
  IF (j->>'unspecified')::int <> 2 THEN RAISE EXCEPTION 'facet FAIL: unspecified expected 2 (D and the empty-array E), got %', j; END IF;
  IF j ? '' OR (SELECT count(*) FROM jsonb_object_keys(j)) <> 4 THEN RAISE EXCEPTION 'facet FAIL: unexpected region keys %', j; END IF;

  -- the region facet is unchanged by the region filter itself (it ignores its own filter)
  IF public.directory_facets(p_specialty_raw => ARRAY['ZZ RDISP'], p_region => ARRAY['Scotland'])->'region' IS DISTINCT FROM j
    THEN RAISE EXCEPTION 'facet FAIL: region facet changed with its own filter'; END IF;

  -- with p_region = {Scotland}: only A matches (via location_regions), seen in the other facets
  j := public.directory_facets(p_specialty_raw => ARRAY['ZZ RDISP'], p_region => ARRAY['Scotland'])->'type';
  IF j <> '{"course": 1}'::jsonb THEN RAISE EXCEPTION 'filter FAIL: Scotland should match exactly course A, got %', j; END IF;
  -- {London}: A and C
  j := public.directory_facets(p_specialty_raw => ARRAY['ZZ RDISP'], p_region => ARRAY['London'])->'type';
  IF j <> '{"course": 2}'::jsonb THEN RAISE EXCEPTION 'filter FAIL: London should match A and C, got %', j; END IF;
  -- {North West}: B only, by its own region as before
  j := public.directory_facets(p_specialty_raw => ARRAY['ZZ RDISP'], p_region => ARRAY['North West'])->'type';
  IF j <> '{"course": 1}'::jsonb THEN RAISE EXCEPTION 'filter FAIL: North West should match B only, got %', j; END IF;
  -- both regions: A, B, C once each (no double count of A)
  j := public.directory_facets(p_specialty_raw => ARRAY['ZZ RDISP'], p_region => ARRAY['London','Scotland'])->'type';
  IF j <> '{"course": 2}'::jsonb THEN RAISE EXCEPTION 'filter FAIL: London+Scotland should give A and C (2), got %', j; END IF;

  -- relevance ids and total agree with the facet filter
  SELECT array_agg(r.id ORDER BY r.id), max(r.total) INTO ids, n
    FROM public.directory_relevance_ids('zzrdisp', p_region => ARRAY['Scotland']) r;
  IF coalesce(cardinality(ids), 0) <> 1 OR n <> 1
     OR (SELECT conference_name FROM public.conferences WHERE id = ids[1]) <> 'Zzrdisp A multi-location'
    THEN RAISE EXCEPTION 'relevance FAIL: Scotland expected course A only, got % (total %)', ids, n; END IF;
  SELECT array_agg(r.id ORDER BY r.id), max(r.total) INTO ids, n
    FROM public.directory_relevance_ids('zzrdisp', p_region => ARRAY['London']) r;
  IF coalesce(cardinality(ids), 0) <> 2 OR n <> 2 THEN RAISE EXCEPTION 'relevance FAIL: London expected A and C, got % (total %)', ids, n; END IF;
  SELECT array_agg(r.id ORDER BY r.id), max(r.total) INTO ids, n
    FROM public.directory_relevance_ids('zzrdisp', p_region => ARRAY['North West']) r;
  IF coalesce(cardinality(ids), 0) <> 1 OR n <> 1
     OR (SELECT conference_name FROM public.conferences WHERE id = ids[1]) <> 'Zzrdisp B north west'
    THEN RAISE EXCEPTION 'relevance FAIL: North West expected course B only, got %', ids; END IF;
  SELECT count(*) INTO n FROM public.directory_relevance_ids('zzrdisp');
  IF n <> 5 THEN RAISE EXCEPTION 'relevance FAIL: no region filter expected 5 synthetic rows, got %', n; END IF;

  -- the view exposes the new columns with the stored values
  IF NOT EXISTS (SELECT 1 FROM public.directory_events
                  WHERE conference_name = 'Zzrdisp A multi-location' AND schedule_type = 'sessions' AND location_count = 5
                    AND location_regions = ARRAY['London','Scotland'] AND location_sample = ARRAY['London','Glasgow','Edinburgh']
                    AND location_region_counts = '{"London":3,"Scotland":2}'::jsonb)
    THEN RAISE EXCEPTION 'view FAIL: new columns not exposed with the stored values'; END IF;
END $$;

-- ===== course_centres: cascade, service role, anon / authenticated blocked =====
DO $$
DECLARE
  cid int;
  n int;
  caught boolean;
BEGIN
  SELECT id INTO cid FROM public.conferences WHERE source_url = 'https://example.invalid/rdisp/e';
  INSERT INTO public.course_centres (course_id, town, region, country)
  VALUES (cid, 'Leeds', 'Yorkshire and the Humber', 'United Kingdom'),
         (cid, 'York', 'Yorkshire and the Humber', 'United Kingdom');

  -- anon: no read, no write
  SET LOCAL ROLE anon;
  caught := FALSE;
  BEGIN PERFORM 1 FROM public.course_centres LIMIT 1;
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RESET ROLE; RAISE EXCEPTION 'anon FAIL: anon can SELECT course_centres'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.course_centres (course_id, town) VALUES (cid, 'Hull');
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RESET ROLE; RAISE EXCEPTION 'anon FAIL: anon can INSERT into course_centres'; END IF;
  caught := FALSE;
  BEGIN PERFORM 1 FROM public.directory_events LIMIT 1;
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RESET ROLE; RAISE EXCEPTION 'anon FAIL: anon can SELECT directory_events'; END IF;
  caught := FALSE;
  BEGIN PERFORM public.directory_facets();
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RESET ROLE; RAISE EXCEPTION 'anon FAIL: anon can EXECUTE directory_facets'; END IF;
  RESET ROLE;

  -- authenticated: the table is unreadable (the website never lists centres)
  SET LOCAL ROLE authenticated;
  caught := FALSE;
  BEGIN PERFORM 1 FROM public.course_centres LIMIT 1;
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RESET ROLE; RAISE EXCEPTION 'authenticated FAIL: can SELECT course_centres'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.course_centres (course_id, town) VALUES (cid, 'Hull');
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RESET ROLE; RAISE EXCEPTION 'authenticated FAIL: can INSERT into course_centres'; END IF;
  -- ... but still reads the directory view and facets, including the new columns
  PERFORM location_regions FROM public.directory_events LIMIT 1;
  PERFORM public.directory_facets();
  RESET ROLE;

  -- service role writes and reads
  SET LOCAL ROLE service_role;
  SELECT count(*) INTO n FROM public.course_centres WHERE course_id = cid;
  IF n <> 2 THEN RESET ROLE; RAISE EXCEPTION 'service FAIL: service_role should read 2 centres, got %', n; END IF;
  RESET ROLE;

  -- ON DELETE CASCADE
  DELETE FROM public.conferences WHERE id = cid;
  SELECT count(*) INTO n FROM public.course_centres WHERE course_id = cid;
  IF n <> 0 THEN RAISE EXCEPTION 'cascade FAIL: % centres survived the course delete', n; END IF;
END $$;

-- ===== structure =====
DO $$
BEGIN
  IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid = 'public.course_centres'::regclass)
    THEN RAISE EXCEPTION 'RLS FAIL: course_centres RLS off'; END IF;
  IF (SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename='course_centres') <> 0
    THEN RAISE EXCEPTION 'RLS FAIL: course_centres has a policy'; END IF;
  IF (SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='course_centres'
        AND column_name ~* '(name|mail|phone|organi|contact|tel)') <> 0
    THEN RAISE EXCEPTION 'PII FAIL: course_centres has a name / email / phone / organiser style column'; END IF;
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;

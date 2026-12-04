-- GENERATED from 20261204000004_directory_layer_ux_a.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes.
-- Run as a role that can read every table (the applier / postgres). It proves SQL behaviour only; the grant
-- posture is proven by the post-apply 20261204000004_checks.txt (and the has_*_privilege asserts below).

BEGIN;

-- ===== 20261204000004_directory_layer_ux_a.sql =====
-- ============================================================
-- Directory data layer for UX Brief A (2026-12-04) -- sections 2.3-2.5, 4.6, 5, 6, 8
-- Exposes the wave-1 contracts (is_non_clinical, country, fx_rates) to the website.
--   1. View directory_events: ALL existing columns kept (country_guess included) + 7 appended:
--      is_non_clinical, country, place_scope, price_from_gbp, price_from_currency, price_band,
--      deadline_sort_key.  (CREATE OR REPLACE VIEW may only append columns, so they go last.)
--   2. directory_facets: old 12-argument signature DROPPED (PostgREST overload ambiguity), new
--      signature = old 12 parameters + p_non_clinical, p_scope, p_country_name, p_band (all defaulted,
--      so a deployed caller that sends only the old parameters keeps working).
--      New facet keys: non_clinical, scope, country_name, band, societies_live. Old keys unchanged.
--   3. home_preview(): live set excludes non-clinical; counts.events is the clinical count;
--      counts.non_clinical is the excluded count.
--   4. directory_relevance_ids(): search relevance ordering for the directory (ts_rank).
-- Access posture unchanged: authenticated only for the view and both RPCs; anon reaches directory
-- data only through home_preview / event_preview / sitemap_events (event_preview and sitemap_events
-- are NOT touched here).
-- Band semantics: medconf-scraper/price_bands.py == medconf-website/src/lib/price-bands.ts.
-- Idempotent to re-apply. No BEGIN/COMMIT (the applier wraps).
-- Rollback: 20261204000004_rollback.sql. Checks: 20261204000004_checks.txt.
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- ------------------------------------------------------------
-- 1. directory_events view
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
  END AS deadline_sort_key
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
WHERE c.archived = FALSE;

-- Posture as today: signed-in users read the view, anon nothing (CREATE OR REPLACE keeps the grants;
-- restated so a re-apply on a drifted database lands on the same posture).
REVOKE SELECT ON public.directory_events FROM PUBLIC, anon;
GRANT SELECT ON public.directory_events TO authenticated;

-- ------------------------------------------------------------
-- 2. directory_facets
-- ------------------------------------------------------------
-- Old signature dropped first: two overloads sharing a name make PostgREST named-argument calls ambiguous.
DROP FUNCTION IF EXISTS public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean
);

-- Standard faceting as before: each facet applies every active filter except its own. Legacy
-- behaviour kept exactly: the legacy p_price filter is NOT applied to the region / country /
-- society / priceBucket / band facets; priceBucket and band ignore p_band too (they are price facets).
-- p_non_clinical: false (default) hides non-clinical events everywhere; true = no filter.
-- p_scope: uk | international | online (place_scope). p_country (legacy) still filters country_guess.
-- p_country_name: canonical country names (conferences.country). p_band: price_band value.
-- p_specialty_raw stays in the base set exactly as before.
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
  p_band text DEFAULT NULL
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
      (p_region IS NULL OR d.region = ANY(p_region)) AS ok_region,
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
      (p_non_clinical IS TRUE OR d.is_non_clinical = FALSE) AS ok_nc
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
        AND ok_scope AND ok_cname AND ok_band AND ok_nc
      GROUP BY 1) x
  ),
  by_type AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT event_type AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_scope AND ok_cname AND ok_band AND ok_nc
      GROUP BY 1) x
  ),
  by_region AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT coalesce(region, 'unspecified') AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_country AND ok_society AND ok_cpd
        AND ok_scope AND ok_cname AND ok_band AND ok_nc
      GROUP BY 1) x
  ),
  by_country AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT country_guess AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_society AND ok_cpd
        AND ok_scope AND ok_cname AND ok_band AND ok_nc
      GROUP BY 1) x
  ),
  by_society AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT coalesce(society, 'unspecified') AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_cpd
        AND ok_scope AND ok_cname AND ok_band AND ok_nc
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
        AND ok_scope AND ok_cname AND ok_nc
      GROUP BY 1) x
  ),
  by_cpd AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT coalesce(cpd_accredited, FALSE)::text AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_price
        AND ok_scope AND ok_cname AND ok_band AND ok_nc
      GROUP BY 1) x
  ),
  by_specialty_raw AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT coalesce(specialty, 'unspecified') AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_scope AND ok_cname AND ok_band AND ok_nc
      GROUP BY 1) x
  ),
  -- new facets ---------------------------------------------------------
  by_scope AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT place_scope AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_cname AND ok_band AND ok_nc
      GROUP BY 1) x
  ),
  -- International countries only, the 60 largest (ties: alphabetical).
  by_country_name AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT country AS k, count(*) AS cnt FROM f
      WHERE place_scope = 'international' AND country IS NOT NULL
        AND ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
        AND ok_scope AND ok_band AND ok_nc
      GROUP BY country
      ORDER BY count(*) DESC, country ASC
      LIMIT 60) x
  ),
  by_band AS (
    SELECT coalesce(jsonb_object_agg(k, cnt), '{}'::jsonb) AS j FROM (
      SELECT price_band AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd
        AND ok_scope AND ok_cname AND ok_nc
      GROUP BY 1) x
  ),
  -- Non-clinical events matching every OTHER active filter (label of the toggle).
  nc_count AS (
    SELECT count(*) AS n FROM f
    WHERE is_non_clinical
      AND ok_format AND ok_type AND ok_region AND ok_country AND ok_society AND ok_cpd AND ok_price
      AND ok_scope AND ok_cname AND ok_band
  ),
  -- Distinct societies over the base set (query, dates, specialty, abstracts) honouring only the
  -- non-clinical switch: with default parameters this is the number of societies that have events.
  societies_live AS (
    SELECT count(DISTINCT society) AS n FROM f
    WHERE ok_nc AND society IS NOT NULL AND society <> ''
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
    'societies_live', (SELECT n FROM societies_live)
  );
$$;

REVOKE ALL ON FUNCTION public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text
) TO authenticated, service_role;

-- ------------------------------------------------------------
-- 3. directory_relevance_ids: ids of one page, best match first
-- ------------------------------------------------------------
-- Same filters as directory_facets (every one applied). Ordered by relevance: a hit in the event's
-- own name counts first (+1, so "ESMO" lists the ESMO congresses before a society page that merely
-- mentions ESMO), then ts_rank on search_vector, then the soonest start date, then id.
-- `total` is the number of matching rows (same on every returned row). Blank query = no rows.
-- p_limit is clamped to 0..200.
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
  p_offset integer DEFAULT 0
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
      AND (p_region IS NULL OR d.region = ANY(p_region))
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
  )
  SELECT hit_id AS id, count(*) OVER () AS total
  FROM hits
  ORDER BY score DESC, hit_start ASC NULLS LAST, hit_id ASC
  LIMIT LEAST(GREATEST(coalesce(p_limit, 30), 0), 200)
  OFFSET GREATEST(coalesce(p_offset, 0), 0);
$$;

REVOKE ALL ON FUNCTION public.directory_relevance_ids(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, integer, integer
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.directory_relevance_ids(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, integer, integer
) TO authenticated, service_role;

-- ------------------------------------------------------------
-- 4. home_preview(): clinical events only
-- ------------------------------------------------------------
-- Differences from the 20261024000001 text: the live CTE excludes is_non_clinical (so tiles,
-- specialty / society counts, this-month and closing-soon exclude them), counts.events is therefore
-- the clinical count, and counts.non_clinical is the number of live non-clinical events left out.
CREATE OR REPLACE FUNCTION public.home_preview()
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  WITH live AS (
    SELECT c.id, c.conference_name, c.specialty, c.event_format, c.start_date,
           c.end_date, c.abstract_open, c.abstract_deadline, s.society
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
               'start_date', start_date, 'end_date', end_date)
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
-- (REVOKE ALL FROM PUBLIC on home_preview is unchanged and persists across CREATE OR REPLACE.)


-- ===== behaviour asserts =====
-- Deterministic rates for the rows below (rolled back with everything else).
INSERT INTO public.fx_rates (currency, rate_to_gbp, source) VALUES ('USD', 0.80, 'dry-run')
  ON CONFLICT (currency) DO UPDATE SET rate_to_gbp = 0.80;
DELETE FROM public.fx_rates WHERE currency = 'BRL';

DO $t$
DECLARE
  cid integer; ok boolean; n bigint; m bigint; first_id integer; first_name text; j jsonb;
  online_id integer; uk_id integer; intl_id integer; unk_id integer;
  free_id integer; usd_id integer; mixed_id integer; brl_id integer; none_id integer;
  b_lo integer; b_100 integer; b_300 integer; b_500 integer; b_99 integer;
  dl_open integer; dl_closed integer; dl_past integer;
  rel_hi integer; rel_lo integer; nc_id integer;
BEGIN
  -- columns -------------------------------------------------------------------------------------
  IF (SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='directory_events'
        AND column_name IN ('country_guess','is_non_clinical','country','place_scope','price_from_gbp','price_from_currency','price_band','deadline_sort_key')) <> 8 THEN
    RAISE EXCEPTION 'D1: view is missing a column (country_guess kept + 7 new expected)';
  END IF;

  -- place_scope ---------------------------------------------------------------------------------
  INSERT INTO conferences (conference_name, source_url, event_format, country) VALUES ('dry-run ps online', 'https://dry-run.invalid/ps1', 'online', 'France') RETURNING id INTO online_id;
  INSERT INTO conferences (conference_name, source_url, event_format, country) VALUES ('dry-run ps uk', 'https://dry-run.invalid/ps2', 'in_person', 'United Kingdom') RETURNING id INTO uk_id;
  INSERT INTO conferences (conference_name, source_url, event_format, country) VALUES ('dry-run ps intl', 'https://dry-run.invalid/ps3', 'hybrid', 'France') RETURNING id INTO intl_id;
  INSERT INTO conferences (conference_name, source_url, event_format) VALUES ('dry-run ps unknown', 'https://dry-run.invalid/ps4', 'in_person') RETURNING id INTO unk_id;
  IF (SELECT place_scope FROM directory_events WHERE id = online_id) <> 'online' THEN RAISE EXCEPTION 'D2: online row (even with a country) must be online'; END IF;
  IF (SELECT place_scope FROM directory_events WHERE id = uk_id) <> 'uk' THEN RAISE EXCEPTION 'D3: UK country must be uk'; END IF;
  IF (SELECT place_scope FROM directory_events WHERE id = intl_id) <> 'international' THEN RAISE EXCEPTION 'D4: non-UK country must be international'; END IF;
  IF (SELECT place_scope FROM directory_events WHERE id = unk_id) <> 'unknown' THEN RAISE EXCEPTION 'D5: no country must be unknown (never guessed)'; END IF;
  IF EXISTS (SELECT 1 FROM directory_events WHERE event_format = 'online' AND place_scope <> 'online') THEN RAISE EXCEPTION 'D6: a live online row is not place_scope online'; END IF;

  -- price bands (same boundaries as price_bands.py) -------------------------------------------------
  INSERT INTO conferences (conference_name, source_url) VALUES ('dry-run price none', 'https://dry-run.invalid/pb0') RETURNING id INTO none_id;

  INSERT INTO conferences (conference_name, source_url) VALUES ('dry-run price free', 'https://dry-run.invalid/pb1') RETURNING id INTO free_id;
  INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency) VALUES (free_id, 'Free', 0, 'EUR');  -- no rate needed for free
  INSERT INTO conferences (conference_name, source_url) VALUES ('dry-run price usd', 'https://dry-run.invalid/pb2') RETURNING id INTO usd_id;
  INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency) VALUES (usd_id, 'Standard', 250, 'USD');  -- 250 * 0.80 = 200
  INSERT INTO conferences (conference_name, source_url) VALUES ('dry-run price mixed', 'https://dry-run.invalid/pb3') RETURNING id INTO mixed_id;
  INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency) VALUES (mixed_id, 'A', 500, 'GBP'), (mixed_id, 'B', 100, 'USD');  -- 500 vs 80 GBP
  INSERT INTO conferences (conference_name, source_url) VALUES ('dry-run price brl', 'https://dry-run.invalid/pb4') RETURNING id INTO brl_id;
  INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency) VALUES (brl_id, 'Standard', 900, 'BRL');  -- no rate -> unknown

  IF (SELECT price_band FROM directory_events WHERE id = none_id) <> 'unknown' THEN RAISE EXCEPTION 'D7: no tiers must be unknown'; END IF;
  IF (SELECT price_band FROM directory_events WHERE id = free_id) <> 'free' THEN RAISE EXCEPTION 'D8: lone zero tier must be free'; END IF;
  IF (SELECT price_band FROM directory_events WHERE id = brl_id) <> 'unknown' OR (SELECT price_from_gbp FROM directory_events WHERE id = brl_id) IS NOT NULL THEN RAISE EXCEPTION 'D9: tier without a rate must be unknown with null price_from_gbp'; END IF;
  IF (SELECT price_from_gbp FROM directory_events WHERE id = usd_id) <> 200 THEN RAISE EXCEPTION 'D10: USD 250 at 0.80 must be GBP 200'; END IF;
  IF (SELECT price_band FROM directory_events WHERE id = usd_id) <> '100-300' THEN RAISE EXCEPTION 'D11: GBP 200 must be 100-300'; END IF;
  IF (SELECT price_from_currency FROM directory_events WHERE id = usd_id) <> 'USD' OR (SELECT price_from FROM directory_events WHERE id = usd_id) <> 250 THEN RAISE EXCEPTION 'D12: display price/currency must stay the raw tier'; END IF;
  IF (SELECT price_from_gbp FROM directory_events WHERE id = mixed_id) <> 80 OR (SELECT price_band FROM directory_events WHERE id = mixed_id) <> 'under-100' THEN RAISE EXCEPTION 'D13: mixed currencies must band on the cheapest GBP equivalent'; END IF;

  -- boundary values, GBP (rate 1): 99.99 / 100 / 300 / 500
  INSERT INTO conferences (conference_name, source_url) VALUES ('dry-run b99', 'https://dry-run.invalid/pb5') RETURNING id INTO b_99;
  INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency) VALUES (b_99, 'x', 99.99, 'GBP');
  INSERT INTO conferences (conference_name, source_url) VALUES ('dry-run b100', 'https://dry-run.invalid/pb6') RETURNING id INTO b_100;
  INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency) VALUES (b_100, 'x', 100, 'GBP');
  INSERT INTO conferences (conference_name, source_url) VALUES ('dry-run b300', 'https://dry-run.invalid/pb7') RETURNING id INTO b_300;
  INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency) VALUES (b_300, 'x', 300, 'GBP');
  INSERT INTO conferences (conference_name, source_url) VALUES ('dry-run b500', 'https://dry-run.invalid/pb8') RETURNING id INTO b_500;
  INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency) VALUES (b_500, 'x', 500, 'GBP');
  IF (SELECT price_band FROM directory_events WHERE id = b_99) <> 'under-100' THEN RAISE EXCEPTION 'D14: 99.99 -> under-100'; END IF;
  IF (SELECT price_band FROM directory_events WHERE id = b_100) <> '100-300' THEN RAISE EXCEPTION 'D15: 100 -> 100-300'; END IF;
  IF (SELECT price_band FROM directory_events WHERE id = b_300) <> '300-500' THEN RAISE EXCEPTION 'D16: 300 -> 300-500'; END IF;
  IF (SELECT price_band FROM directory_events WHERE id = b_500) <> 'over-500' THEN RAISE EXCEPTION 'D17: 500 -> over-500'; END IF;
  IF EXISTS (SELECT 1 FROM directory_events WHERE price_band NOT IN ('unknown','free','under-100','100-300','300-500','over-500')) THEN RAISE EXCEPTION 'D18: unexpected band value'; END IF;

  -- deadline_sort_key ------------------------------------------------------------------------------
  INSERT INTO conferences (conference_name, source_url, abstract_open, abstract_deadline) VALUES ('dry-run dl open', 'https://dry-run.invalid/dl1', true, current_date + 10) RETURNING id INTO dl_open;
  INSERT INTO conferences (conference_name, source_url, abstract_open, abstract_deadline) VALUES ('dry-run dl closed flag', 'https://dry-run.invalid/dl2', false, current_date + 10) RETURNING id INTO dl_closed;
  INSERT INTO conferences (conference_name, source_url, abstract_open, abstract_deadline) VALUES ('dry-run dl past', 'https://dry-run.invalid/dl3', true, current_date - 1) RETURNING id INTO dl_past;
  IF (SELECT deadline_sort_key FROM directory_events WHERE id = dl_open) IS DISTINCT FROM current_date + 10 THEN RAISE EXCEPTION 'D19: open future deadline must be the sort key'; END IF;
  IF (SELECT deadline_sort_key FROM directory_events WHERE id = dl_closed) IS NOT NULL THEN RAISE EXCEPTION 'D20: abstract_open false must give null'; END IF;
  IF (SELECT deadline_sort_key FROM directory_events WHERE id = dl_past) IS NOT NULL THEN RAISE EXCEPTION 'D21: past deadline must give null'; END IF;

  -- facets: non-clinical handling -----------------------------------------------------------------
  INSERT INTO conferences (conference_name, source_url) VALUES ('dry-run Annual Awards Dinner', 'https://dry-run.invalid/nc1') RETURNING id INTO nc_id;
  IF NOT (SELECT is_non_clinical FROM directory_events WHERE id = nc_id) THEN RAISE EXCEPTION 'F0: view must expose is_non_clinical'; END IF;
  SELECT sum(value::int) INTO n FROM jsonb_each_text(directory_facets() -> 'format');
  SELECT count(*) INTO m FROM directory_events WHERE is_non_clinical = false;
  IF n <> m THEN RAISE EXCEPTION 'F1: default facets (%) must equal clinical live count (%)', n, m; END IF;
  SELECT sum(value::int) INTO n FROM jsonb_each_text(directory_facets(p_non_clinical => true) -> 'format');
  SELECT count(*) INTO m FROM directory_events;
  IF n <> m THEN RAISE EXCEPTION 'F2: p_non_clinical => true (%) must equal the full count (%)', n, m; END IF;
  IF (directory_facets() ->> 'non_clinical')::int <> (SELECT count(*) FROM directory_events WHERE is_non_clinical) THEN RAISE EXCEPTION 'F3: non_clinical facet must be the non-clinical count'; END IF;
  IF (directory_facets() ->> 'non_clinical')::int < 1 THEN RAISE EXCEPTION 'F4: the dry-run dinner must be counted as non-clinical'; END IF;
  IF (directory_facets(p_format => ARRAY['online']) ->> 'non_clinical')::int > (directory_facets() ->> 'non_clinical')::int THEN RAISE EXCEPTION 'F5: non_clinical facet must honour the other filters'; END IF;
  IF (directory_facets() ->> 'societies_live')::int <> (SELECT count(DISTINCT society) FROM directory_events WHERE is_non_clinical = false AND society IS NOT NULL AND society <> '') THEN RAISE EXCEPTION 'F6: societies_live'; END IF;

  -- facets: new keys and filters ---------------------------------------------------------------------
  j := directory_facets();
  IF NOT (j ? 'scope' AND j ? 'country_name' AND j ? 'band' AND j ? 'non_clinical' AND j ? 'societies_live'
          AND j ? 'format' AND j ? 'type' AND j ? 'region' AND j ? 'country' AND j ? 'society' AND j ? 'priceBucket' AND j ? 'cpd' AND j ? 'specialtyRaw') THEN
    RAISE EXCEPTION 'F7: facet keys incomplete';
  END IF;
  IF (directory_facets(p_scope => 'international') -> 'scope' ->> 'international')::int <> (SELECT count(*) FROM directory_events WHERE is_non_clinical = false AND place_scope = 'international') THEN
    RAISE EXCEPTION 'F8: scope facet counts every scope even when one is selected (own filter excluded)'; END IF;
  IF (SELECT count(*) FROM directory_events WHERE is_non_clinical = false AND place_scope = 'international') >
     (SELECT coalesce(sum(value::int), 0) FROM jsonb_each_text(directory_facets(p_scope => 'international') -> 'format')) THEN
    RAISE EXCEPTION 'F9: p_scope filter lost rows'; END IF;
  IF (SELECT coalesce(sum(value::int), 0) FROM jsonb_each_text(directory_facets(p_scope => 'online') -> 'format')) <>
     (SELECT count(*) FROM directory_events WHERE is_non_clinical = false AND place_scope = 'online') THEN RAISE EXCEPTION 'F10: p_scope online'; END IF;
  IF (SELECT coalesce(sum(value::int), 0) FROM jsonb_each_text(directory_facets(p_country_name => ARRAY['France']) -> 'format')) <>
     (SELECT count(*) FROM directory_events WHERE is_non_clinical = false AND country = 'France') THEN RAISE EXCEPTION 'F11: p_country_name'; END IF;
  IF (SELECT coalesce(sum(value::int), 0) FROM jsonb_each_text(directory_facets(p_band => 'free') -> 'format')) <>
     (SELECT count(*) FROM directory_events WHERE is_non_clinical = false AND price_band = 'free') THEN RAISE EXCEPTION 'F12: p_band'; END IF;
  IF (SELECT count(*) FROM jsonb_object_keys(directory_facets() -> 'country_name')) > 60 THEN RAISE EXCEPTION 'F13: country_name must list at most 60'; END IF;
  IF directory_facets() -> 'country_name' ? 'United Kingdom' THEN RAISE EXCEPTION 'F14: country_name is international only'; END IF;
  IF (directory_facets() -> 'country_name' ->> 'France')::int IS DISTINCT FROM (SELECT count(*) FROM directory_events WHERE is_non_clinical = false AND place_scope = 'international' AND country = 'France') THEN RAISE EXCEPTION 'F15: country_name France count'; END IF;
  IF (directory_facets() -> 'band' ->> 'free')::int IS DISTINCT FROM (SELECT count(*) FROM directory_events WHERE is_non_clinical = false AND price_band = 'free') THEN RAISE EXCEPTION 'F16: band free count'; END IF;
  -- the legacy country_guess filter still works
  IF (SELECT coalesce(sum(value::int), 0) FROM jsonb_each_text(directory_facets(p_country => 'uk') -> 'format')) <>
     (SELECT count(*) FROM directory_events WHERE is_non_clinical = false AND country_guess = 'uk') THEN RAISE EXCEPTION 'F17: legacy p_country'; END IF;

  -- old-style call: every legacy parameter by name, none of the new ones ---------------------------------
  j := directory_facets(p_q := null, p_date_from := null, p_date_to := null, p_format := null, p_type := null,
                        p_specialty_raw := null, p_region := null, p_country := null, p_price := null,
                        p_society := null, p_cpd := null, p_abstracts_open := null);
  IF NOT (j ? 'format') THEN RAISE EXCEPTION 'F18: old-style named call failed'; END IF;
  IF (SELECT count(*) FROM pg_proc WHERE pronamespace = 'public'::regnamespace AND proname = 'directory_facets') <> 1 THEN RAISE EXCEPTION 'F19: more than one directory_facets overload'; END IF;

  -- home_preview ------------------------------------------------------------------------------------------
  j := home_preview();
  IF (j -> 'counts' ->> 'events')::int <> (SELECT count(*) FROM conferences WHERE archived = false AND is_non_clinical = false
        AND (start_date IS NULL OR start_date >= current_date OR end_date >= current_date)) THEN RAISE EXCEPTION 'H1: counts.events must be the live clinical count'; END IF;
  IF (j -> 'counts' ->> 'non_clinical')::int <> (SELECT count(*) FROM conferences WHERE archived = false AND is_non_clinical = true
        AND (start_date IS NULL OR start_date >= current_date OR end_date >= current_date)) OR (j -> 'counts' ->> 'non_clinical')::int < 1 THEN RAISE EXCEPTION 'H2: counts.non_clinical'; END IF;
  IF EXISTS (SELECT 1 FROM jsonb_array_elements(j -> 'this_month') e WHERE (e ->> 'id')::int IN (SELECT id FROM conferences WHERE is_non_clinical)) THEN RAISE EXCEPTION 'H3: this_month lists a non-clinical event'; END IF;
  IF EXISTS (SELECT 1 FROM jsonb_array_elements(j -> 'closing_soon') e WHERE (e ->> 'id')::int IN (SELECT id FROM conferences WHERE is_non_clinical)) THEN RAISE EXCEPTION 'H4: closing_soon lists a non-clinical event'; END IF;
  IF NOT (j ? 'closing_soon' AND j ? 'specialties' AND j ? 'societies') THEN RAISE EXCEPTION 'H5: home_preview lost a key'; END IF;

  -- relevance ordering -------------------------------------------------------------------------------------------
  INSERT INTO conferences (conference_name, source_url, description) VALUES ('dry-run zqvrelevance congress', 'https://dry-run.invalid/rl1', 'unrelated text') RETURNING id INTO rel_hi;
  INSERT INTO conferences (conference_name, source_url, description, start_date) VALUES ('dry-run other society page', 'https://dry-run.invalid/rl2', 'zqvrelevance zqvrelevance zqvrelevance zqvrelevance mentioned often', current_date) RETURNING id INTO rel_lo;
  SELECT (array_agg(r.id))[1] INTO first_id FROM directory_relevance_ids('zqvrelevance') r;
  IF first_id IS DISTINCT FROM rel_hi THEN RAISE EXCEPTION 'R1: a title hit must rank before a description-only mention (got %, want %)', first_id, rel_hi; END IF;
  IF (SELECT count(*) FROM directory_relevance_ids('zqvrelevance')) <> 2 OR (SELECT min(total) FROM directory_relevance_ids('zqvrelevance')) <> 2 THEN RAISE EXCEPTION 'R2: total'; END IF;
  IF (SELECT count(*) FROM directory_relevance_ids('zqvrelevance', p_limit => 1, p_offset => 1)) <> 1 OR (SELECT id FROM directory_relevance_ids('zqvrelevance', p_limit => 1, p_offset => 1)) <> rel_lo THEN RAISE EXCEPTION 'R3: paging'; END IF;
  IF (SELECT count(*) FROM directory_relevance_ids('')) <> 0 OR (SELECT count(*) FROM directory_relevance_ids('   ')) <> 0 OR (SELECT count(*) FROM directory_relevance_ids(NULL)) <> 0 THEN RAISE EXCEPTION 'R4: blank query must return nothing'; END IF;
  IF (SELECT count(*) FROM directory_relevance_ids('zqvrelevance', p_scope => 'online')) <> 0 THEN RAISE EXCEPTION 'R5: filters must apply'; END IF;
  -- non-clinical rows are hidden here too unless asked for
  INSERT INTO conferences (conference_name, source_url) VALUES ('dry-run zqvnc Annual Awards Dinner', 'https://dry-run.invalid/rl3');
  IF (SELECT count(*) FROM directory_relevance_ids('zqvnc')) <> 0 OR (SELECT count(*) FROM directory_relevance_ids('zqvnc', p_non_clinical => true)) <> 1 THEN RAISE EXCEPTION 'R6: non-clinical switch'; END IF;
  -- the production case from brief A6.1: ESMO congresses first (only when ESMO rows exist)
  IF EXISTS (SELECT 1 FROM directory_events WHERE conference_name ILIKE '%ESMO%' AND is_non_clinical = false) THEN
    SELECT (array_agg(r.id))[1] INTO first_id FROM directory_relevance_ids('ESMO') r;
    SELECT e.conference_name INTO first_name FROM directory_events e WHERE e.id = first_id;
    IF first_name IS NULL OR first_name NOT ILIKE '%ESMO%' THEN RAISE EXCEPTION 'R7: first result for "ESMO" is "%"', first_name; END IF;
  END IF;

  -- grants (as proven by the role running this script; the per-role posture is also in the checks file) ------------
  IF has_function_privilege('anon', 'public.directory_facets(text,date,date,text[],text[],text[],text[],text,text,text[],boolean,boolean,boolean,text,text[],text)', 'EXECUTE') THEN RAISE EXCEPTION 'G1: anon must not execute directory_facets'; END IF;
  IF has_function_privilege('anon', 'public.directory_relevance_ids(text,date,date,text[],text[],text[],text[],text,text,text[],boolean,boolean,boolean,text,text[],text,integer,integer)', 'EXECUTE') THEN RAISE EXCEPTION 'G2: anon must not execute directory_relevance_ids'; END IF;
  IF NOT has_function_privilege('authenticated', 'public.directory_facets(text,date,date,text[],text[],text[],text[],text,text,text[],boolean,boolean,boolean,text,text[],text)', 'EXECUTE')
     OR NOT has_function_privilege('authenticated', 'public.directory_relevance_ids(text,date,date,text[],text[],text[],text[],text,text,text[],boolean,boolean,boolean,text,text[],text,integer,integer)', 'EXECUTE') THEN RAISE EXCEPTION 'G3: authenticated must execute both RPCs'; END IF;
  IF has_table_privilege('anon', 'public.directory_events', 'SELECT') OR NOT has_table_privilege('authenticated', 'public.directory_events', 'SELECT') THEN RAISE EXCEPTION 'G4: view posture'; END IF;
  IF NOT (has_function_privilege('anon', 'public.home_preview()', 'EXECUTE') AND has_function_privilege('anon', 'public.event_preview(integer)', 'EXECUTE') AND has_function_privilege('anon', 'public.sitemap_events()', 'EXECUTE')) THEN RAISE EXCEPTION 'G5: anon teaser functions must stay executable'; END IF;
END $t$;

ROLLBACK;

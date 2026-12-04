-- Rollback of 20261204000004_directory_layer_ux_a.sql. Not applied automatically.
-- Restores the 20261002000000 view and facets and the pre-UX-A home_preview(), all verbatim, with the
-- access posture of 20261024000002 (authenticated only; anon nothing on the view and the facets).
-- Apply AFTER reverting any website code that sends p_non_clinical / p_scope / p_country_name / p_band,
-- reads the appended view columns, or calls directory_relevance_ids.
-- A view cannot lose columns through CREATE OR REPLACE, so it is dropped and recreated (nothing
-- depends on it: the functions are SQL-language and resolve the view at call time).
SET LOCAL lock_timeout = '10s';

DROP FUNCTION IF EXISTS public.directory_relevance_ids(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, integer, integer
);
DROP FUNCTION IF EXISTS public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text
);
DROP FUNCTION IF EXISTS public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean
);
DROP VIEW IF EXISTS public.directory_events;

CREATE OR REPLACE VIEW directory_events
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
  c.search_vector
FROM conferences c
LEFT JOIN scraper_sources s ON s.id = c.source_id
LEFT JOIN LATERAL (
  SELECT
    MIN(pt.price_gbp) AS price_from,
    (array_agg(pt.currency ORDER BY pt.price_gbp ASC))[1] AS price_currency
  FROM pricing_tiers pt
  WHERE pt.conference_id = c.id
) p ON true
WHERE c.archived = FALSE;


REVOKE SELECT ON public.directory_events FROM PUBLIC, anon;
GRANT SELECT ON public.directory_events TO authenticated;

CREATE OR REPLACE FUNCTION directory_facets(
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
  p_abstracts_open boolean DEFAULT NULL
)
RETURNS jsonb
LANGUAGE sql
STABLE
SECURITY INVOKER
AS $$
  WITH base AS (
    -- Filters common to every facet: full-text search, date range,
    -- specialty and abstracts-open. (Format/type/region/country/price/
    -- society are applied per-facet below so each facet excludes itself.)
    SELECT *
    FROM directory_events d
    WHERE (p_q IS NULL OR p_q = '' OR d.search_vector @@ websearch_to_tsquery('english', p_q))
      AND (p_date_from IS NULL OR d.start_date >= p_date_from)
      AND (p_date_to IS NULL OR d.start_date <= p_date_to)
      AND (p_specialty_raw IS NULL OR d.specialty = ANY(p_specialty_raw))
      AND (p_abstracts_open IS NULL OR d.abstract_open = p_abstracts_open)
  ),
  by_format AS (
    SELECT coalesce(jsonb_object_agg(coalesce(event_format, 'unspecified'), cnt), '{}'::jsonb) AS j
    FROM (
      SELECT event_format, count(*) AS cnt FROM base
      WHERE (p_type IS NULL OR event_type = ANY(p_type))
        AND (p_region IS NULL OR region = ANY(p_region))
        AND (p_country IS NULL OR country_guess = p_country)
        AND (p_society IS NULL OR society = ANY(p_society))
        AND (p_cpd IS NULL OR cpd_accredited = p_cpd)
        AND (
          p_price IS NULL OR p_price = 'any'
          OR (p_price = 'free' AND price_from = 0)
          OR (p_price = 'under-100' AND price_from IS NOT NULL AND price_from < 100)
          OR (p_price = 'under-300' AND price_from IS NOT NULL AND price_from < 300)
        )
      GROUP BY event_format
    ) x
  ),
  by_type AS (
    SELECT coalesce(jsonb_object_agg(event_type, cnt), '{}'::jsonb) AS j
    FROM (
      SELECT event_type, count(*) AS cnt FROM base
      WHERE (p_format IS NULL OR event_format = ANY(p_format))
        AND (p_region IS NULL OR region = ANY(p_region))
        AND (p_country IS NULL OR country_guess = p_country)
        AND (p_society IS NULL OR society = ANY(p_society))
        AND (p_cpd IS NULL OR cpd_accredited = p_cpd)
        AND (
          p_price IS NULL OR p_price = 'any'
          OR (p_price = 'free' AND price_from = 0)
          OR (p_price = 'under-100' AND price_from IS NOT NULL AND price_from < 100)
          OR (p_price = 'under-300' AND price_from IS NOT NULL AND price_from < 300)
        )
      GROUP BY event_type
    ) x
  ),
  by_region AS (
    SELECT coalesce(jsonb_object_agg(coalesce(region, 'unspecified'), cnt), '{}'::jsonb) AS j
    FROM (
      SELECT region, count(*) AS cnt FROM base
      WHERE (p_format IS NULL OR event_format = ANY(p_format))
        AND (p_type IS NULL OR event_type = ANY(p_type))
        AND (p_country IS NULL OR country_guess = p_country)
        AND (p_society IS NULL OR society = ANY(p_society))
        AND (p_cpd IS NULL OR cpd_accredited = p_cpd)
      GROUP BY region
    ) x
  ),
  by_country AS (
    SELECT coalesce(jsonb_object_agg(country_guess, cnt), '{}'::jsonb) AS j
    FROM (
      SELECT country_guess, count(*) AS cnt FROM base
      WHERE (p_format IS NULL OR event_format = ANY(p_format))
        AND (p_type IS NULL OR event_type = ANY(p_type))
        AND (p_region IS NULL OR region = ANY(p_region))
        AND (p_society IS NULL OR society = ANY(p_society))
        AND (p_cpd IS NULL OR cpd_accredited = p_cpd)
      GROUP BY country_guess
    ) x
  ),
  by_society AS (
    SELECT coalesce(jsonb_object_agg(coalesce(society, 'unspecified'), cnt), '{}'::jsonb) AS j
    FROM (
      SELECT society, count(*) AS cnt FROM base
      WHERE (p_format IS NULL OR event_format = ANY(p_format))
        AND (p_type IS NULL OR event_type = ANY(p_type))
        AND (p_region IS NULL OR region = ANY(p_region))
        AND (p_country IS NULL OR country_guess = p_country)
        AND (p_cpd IS NULL OR cpd_accredited = p_cpd)
      GROUP BY society
    ) x
  ),
  by_price_bucket AS (
    SELECT coalesce(jsonb_object_agg(bucket, cnt), '{}'::jsonb) AS j
    FROM (
      SELECT
        CASE
          WHEN price_from IS NULL THEN 'unknown'
          WHEN price_from = 0 THEN 'free'
          WHEN price_from < 100 THEN 'under-100'
          WHEN price_from < 300 THEN 'under-300'
          ELSE 'over-300'
        END AS bucket,
        count(*) AS cnt
      FROM base
      WHERE (p_format IS NULL OR event_format = ANY(p_format))
        AND (p_type IS NULL OR event_type = ANY(p_type))
        AND (p_region IS NULL OR region = ANY(p_region))
        AND (p_country IS NULL OR country_guess = p_country)
        AND (p_society IS NULL OR society = ANY(p_society))
        AND (p_cpd IS NULL OR cpd_accredited = p_cpd)
      GROUP BY bucket
    ) x
  ),
  by_cpd AS (
    SELECT coalesce(jsonb_object_agg(cpd_accredited::text, cnt), '{}'::jsonb) AS j
    FROM (
      SELECT cpd_accredited, count(*) AS cnt FROM base
      WHERE (p_format IS NULL OR event_format = ANY(p_format))
        AND (p_type IS NULL OR event_type = ANY(p_type))
        AND (p_region IS NULL OR region = ANY(p_region))
        AND (p_country IS NULL OR country_guess = p_country)
        AND (p_society IS NULL OR society = ANY(p_society))
        AND (
          p_price IS NULL OR p_price = 'any'
          OR (p_price = 'free' AND price_from = 0)
          OR (p_price = 'under-100' AND price_from IS NOT NULL AND price_from < 100)
          OR (p_price = 'under-300' AND price_from IS NOT NULL AND price_from < 300)
        )
      GROUP BY cpd_accredited
    ) x
  ),
  -- Raw specialty counts (all filters except specialty itself applied).
  -- Rolled up to canonical parents in TypeScript — see queryFacets() in
  -- directory-query.ts.
  by_specialty_raw AS (
    SELECT coalesce(jsonb_object_agg(coalesce(specialty, 'unspecified'), cnt), '{}'::jsonb) AS j
    FROM (
      SELECT specialty, count(*) AS cnt FROM base
      WHERE (p_format IS NULL OR event_format = ANY(p_format))
        AND (p_type IS NULL OR event_type = ANY(p_type))
        AND (p_region IS NULL OR region = ANY(p_region))
        AND (p_country IS NULL OR country_guess = p_country)
        AND (p_society IS NULL OR society = ANY(p_society))
        AND (p_cpd IS NULL OR cpd_accredited = p_cpd)
        AND (
          p_price IS NULL OR p_price = 'any'
          OR (p_price = 'free' AND price_from = 0)
          OR (p_price = 'under-100' AND price_from IS NOT NULL AND price_from < 100)
          OR (p_price = 'under-300' AND price_from IS NOT NULL AND price_from < 300)
        )
      GROUP BY specialty
    ) x
  )
  SELECT jsonb_build_object(
    'format', (SELECT j FROM by_format),
    'type', (SELECT j FROM by_type),
    'region', (SELECT j FROM by_region),
    'country', (SELECT j FROM by_country),
    'society', (SELECT j FROM by_society),
    'priceBucket', (SELECT j FROM by_price_bucket),
    'cpd', (SELECT j FROM by_cpd),
    'specialtyRaw', (SELECT j FROM by_specialty_raw)
  );
$$;


REVOKE EXECUTE ON FUNCTION public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean
) TO authenticated, service_role;

-- home_preview() as of 20261024000001 (supabase_schema.sql before UX Brief A).
CREATE OR REPLACE FUNCTION public.home_preview()
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  WITH live AS (
    SELECT c.id, c.conference_name, c.specialty, c.event_format, c.start_date,
           c.end_date, c.abstract_open, c.abstract_deadline, s.society
    FROM public.conferences c
    LEFT JOIN public.scraper_sources s ON s.id = c.source_id
    WHERE c.archived = FALSE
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
      'active_sources', (SELECT count(*) FROM public.scraper_sources WHERE active = TRUE)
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

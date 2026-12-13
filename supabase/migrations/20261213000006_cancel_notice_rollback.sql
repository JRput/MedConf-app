-- ============================================================
-- Rollback of 20261213000006_cancel_notice.sql. A view cannot lose a column through CREATE OR REPLACE, so
-- directory_events is dropped and re-created with the 20261212000001 text verbatim (no other object depends on it:
-- pg_depend checked 2026-12-13), grants re-applied; event_preview re-created with the 20261205000005 text verbatim;
-- then the CHECK and the column are dropped (any stored notice text is lost - the scraper re-detects it).
-- No BEGIN/COMMIT (the applier wraps).
-- ============================================================

SET LOCAL lock_timeout = '10s';

DROP VIEW IF EXISTS public.directory_events;

CREATE VIEW public.directory_events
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
    AND coalesce(pt.tier_label, '') !~* 'on request'   -- OB3: an on-request rate is never the "from" price
) p ON true
LEFT JOIN LATERAL (
  SELECT MIN(pt.price_gbp * fx.rate_to_gbp) AS price_from_gbp
  FROM public.pricing_tiers pt
  JOIN public.fx_rates fx ON fx.currency = pt.currency
  WHERE pt.conference_id = c.id
    AND coalesce(pt.tier_label, '') !~* 'on request'   -- OB3
) g ON true
LEFT JOIN LATERAL (
  SELECT MIN(pt.early_bird_deadline) AS next_early_bird_deadline
  FROM public.pricing_tiers pt
  WHERE pt.conference_id = c.id AND pt.early_bird_deadline >= current_date
) eb ON true
WHERE c.archived = FALSE;

REVOKE SELECT ON public.directory_events FROM PUBLIC, anon;
GRANT SELECT ON public.directory_events TO authenticated;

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

ALTER TABLE public.conferences DROP CONSTRAINT IF EXISTS conferences_cancel_notice_len;
ALTER TABLE public.conferences DROP COLUMN IF EXISTS cancel_notice;

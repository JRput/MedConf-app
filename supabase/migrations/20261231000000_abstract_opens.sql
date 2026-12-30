-- ============================================================
-- Abstract opening dates (owner approved the build 2026-12-30)
--   1. conferences.abstract_opens (exact day submissions open) and abstract_opens_text (the organiser's wording when
--      there is no exact day, e.g. 'in June 2027'). Written only by abstract_nightly.py (service role).
--   2. directory_events: + abstract_opens, abstract_opens_text, abstract_opening_soon (last three columns)
--   3. directory_facets / directory_relevance_ids: + p_abstracts_opening (last parameter, default false)
--   4. reminders: type 'abstract_opens' (lead 0 = on the day), under the existing "abstract" setting;
--      resync_auto_reminders() also creates the two abstract reminders for events that were saved before their
--      dates were published (returns a third column, created)
-- Everything else in these objects is their previous text (view 20261213000006, functions 20261205000004,
-- 20261205000002, 20261205000000). The current site and scraper keep working after this migration and before the
-- release: only additions, and the new parameters have defaults.
-- Idempotent. No BEGIN/COMMIT (the applier wraps). Rollback: 20261231000000_abstract_opens_rollback.sql.
-- Apply: cd medconf-scraper && ./.venv/bin/python apply_migration.py ../supabase/migrations/20261231000000_abstract_opens.sql
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- 1. columns
ALTER TABLE public.conferences ADD COLUMN IF NOT EXISTS abstract_opens date NULL;
ALTER TABLE public.conferences ADD COLUMN IF NOT EXISTS abstract_opens_text text NULL;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint
                  WHERE conrelid = 'public.conferences'::regclass AND conname = 'conferences_abstract_opens_text_len') THEN
    ALTER TABLE public.conferences ADD CONSTRAINT conferences_abstract_opens_text_len
      CHECK (abstract_opens_text IS NULL OR char_length(abstract_opens_text) BETWEEN 1 AND 200);
  END IF;
END $$;
COMMENT ON COLUMN public.conferences.abstract_opens IS
  'The exact day abstract submissions open (or opened), as the organiser states it. Migration 20261231000000.';
COMMENT ON COLUMN public.conferences.abstract_opens_text IS
  'When submissions open, in words, only when there is no exact day (''in June 2027'', ''soon''). Migration 20261231000000.';

-- 2. view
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
  c.location_region_counts,
  -- appended by 20261213000006 (D3-T2) ----------------------------------------
  (c.cancel_notice IS NOT NULL) AS may_be_cancelled,
  -- appended by 20261231000000 ------------------------------------------------
  c.abstract_opens,
  c.abstract_opens_text,
  COALESCE(
    c.abstract_open IS NOT TRUE
    AND (c.abstract_opens >= current_date OR (c.abstract_opens IS NULL AND c.abstract_opens_text IS NOT NULL))
    AND (c.abstract_deadline IS NULL OR c.abstract_deadline >= current_date)
    AND (c.start_date IS NULL OR c.start_date > current_date),
    FALSE) AS abstract_opening_soon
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

-- 3. directory functions (old signatures dropped first: two overloads make named-argument calls ambiguous)
DROP FUNCTION IF EXISTS public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, boolean
);
DROP FUNCTION IF EXISTS public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, boolean, boolean
);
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
  p_early_bird_soon boolean DEFAULT false,
  p_abstracts_opening boolean DEFAULT false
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
      AND (p_abstracts_opening IS NOT TRUE OR d.abstract_opening_soon)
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
  boolean, text, text[], text, boolean, boolean
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.directory_facets(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, boolean, boolean
) TO authenticated, service_role;

DROP FUNCTION IF EXISTS public.directory_relevance_ids(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, integer, integer, boolean
);
DROP FUNCTION IF EXISTS public.directory_relevance_ids(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, integer, integer, boolean, boolean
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
  p_early_bird_soon boolean DEFAULT false,
  p_abstracts_opening boolean DEFAULT false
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
      AND (p_abstracts_opening IS NOT TRUE OR d.abstract_opening_soon)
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
  boolean, text, text[], text, integer, integer, boolean, boolean
) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.directory_relevance_ids(
  text, date, date, text[], text[], text[], text[], text, text, text[], boolean, boolean,
  boolean, text, text[], text, integer, integer, boolean, boolean
) TO authenticated, service_role;

-- 4. reminders
ALTER TABLE public.user_reminders DROP CONSTRAINT IF EXISTS user_reminders_reminder_type_check;
ALTER TABLE public.user_reminders ADD CONSTRAINT user_reminders_reminder_type_check
  CHECK (reminder_type IN ('abstract_deadline','abstract_opens','conference_start','registration_deadline'));

CREATE OR REPLACE FUNCTION public.reminder_target(p_conference integer, p_type text)
RETURNS date
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
  SELECT CASE p_type
    WHEN 'abstract_deadline' THEN
      CASE WHEN c.abstract_open IS TRUE AND c.abstract_deadline >= current_date
           THEN c.abstract_deadline END
    -- The day submissions open. On the day itself the page may already say "open", so today counts either way.
    WHEN 'abstract_opens' THEN
      CASE WHEN c.abstract_opens = current_date
             OR (c.abstract_opens > current_date AND c.abstract_open IS NOT TRUE)
           THEN c.abstract_opens END
    WHEN 'registration_deadline' THEN
      (SELECT MIN(pt.early_bird_deadline) FROM public.pricing_tiers pt
        WHERE pt.conference_id = c.id AND pt.early_bird_deadline >= current_date)
    WHEN 'conference_start' THEN
      CASE
        WHEN c.is_on_demand IS TRUE THEN NULL
        WHEN EXISTS (SELECT 1 FROM public.course_sessions cs WHERE cs.course_id = c.id)
          THEN (SELECT MIN(cs.start_date) FROM public.course_sessions cs
                 WHERE cs.course_id = c.id AND cs.start_date >= current_date)
        WHEN c.start_date >= current_date THEN c.start_date
      END
  END
  FROM public.conferences c
  WHERE c.id = p_conference AND c.archived = FALSE;
$$;
REVOKE ALL ON FUNCTION public.reminder_target(integer, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.reminder_target(integer, text) TO service_role;

CREATE OR REPLACE FUNCTION public.auto_reminders_for_save(p_user uuid, p_conference integer)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
DECLARE
  v_abs  boolean := true;
  v_eb   boolean := true;
  v_st   boolean := true;
  r      record;
  v_target date;
  v_n    integer;
  v_total integer := 0;
BEGIN
  SELECT np.auto_remind_abstract, np.auto_remind_early_bird, np.auto_remind_start
    INTO v_abs, v_eb, v_st
    FROM public.notification_preferences np WHERE np.id = p_user;
  IF NOT FOUND THEN v_abs := true; v_eb := true; v_st := true; END IF;

  FOR r IN
    SELECT * FROM (VALUES
      ('abstract_deadline',     7, v_abs),
      ('abstract_opens',        0, v_abs),
      ('registration_deadline', 7, v_eb),
      ('conference_start',      3, v_st)
    ) AS t(rtype, lead, enabled)
  LOOP
    CONTINUE WHEN NOT r.enabled;
    v_target := public.reminder_target(p_conference, r.rtype);
    CONTINUE WHEN v_target IS NULL;

    INSERT INTO public.user_reminders AS ur
      (user_id, conference_id, reminder_type, lead_time_days, target_date, scheduled_for, status, source)
    VALUES
      (p_user, p_conference, r.rtype, r.lead, v_target, GREATEST(v_target - r.lead, current_date), 'scheduled', 'auto')
    ON CONFLICT (user_id, conference_id, reminder_type, lead_time_days) DO UPDATE
      SET target_date   = EXCLUDED.target_date,
          scheduled_for = EXCLUDED.scheduled_for,
          status        = CASE WHEN ur.status = 'cancelled' THEN 'scheduled' ELSE ur.status END,
          updated_at    = now()
      WHERE ur.source = 'auto' AND ur.status IN ('scheduled','cancelled')
        AND (ur.target_date IS DISTINCT FROM EXCLUDED.target_date OR ur.status = 'cancelled');
    GET DIAGNOSTICS v_n = ROW_COUNT;
    v_total := v_total + v_n;
  END LOOP;
  RETURN v_total;
END $$;
REVOKE ALL ON FUNCTION public.auto_reminders_for_save(uuid, integer) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.auto_reminders_for_save(uuid, integer) TO service_role;

DROP FUNCTION IF EXISTS public.resync_auto_reminders();
CREATE OR REPLACE FUNCTION public.resync_auto_reminders()
RETURNS TABLE(updated integer, cancelled integer, created integer)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
DECLARE
  v_updated integer := 0;
  v_cancelled integer := 0;
  v_created integer := 0;
BEGIN
  WITH cur AS (
    SELECT ur.id, ur.lead_time_days, ur.target_date AS old_target,
           public.reminder_target(ur.conference_id, ur.reminder_type) AS new_target
    FROM public.user_reminders ur
    WHERE ur.status = 'scheduled' AND ur.source = 'auto'
  ),
  upd AS (
    UPDATE public.user_reminders ur
       SET target_date   = cur.new_target,
           scheduled_for = GREATEST(cur.new_target - cur.lead_time_days, current_date),
           updated_at    = now()
      FROM cur
     WHERE ur.id = cur.id AND cur.new_target IS NOT NULL AND cur.new_target <> cur.old_target
    RETURNING 1
  ),
  can AS (
    UPDATE public.user_reminders ur
       SET status = 'cancelled', updated_at = now()
      FROM cur
     WHERE ur.id = cur.id AND cur.new_target IS NULL
    RETURNING 1
  )
  SELECT (SELECT count(*) FROM upd), (SELECT count(*) FROM can) INTO v_updated, v_cancelled;

  -- Abstract dates are often published after the event was saved: give those saves their two abstract reminders
  -- now. A row the user made or switched off (source 'manual') and a sent one are never touched; a cancelled
  -- auto row comes back when its date does.
  WITH wanted AS (
    SELECT sc.user_id, sc.conference_id, k.rtype, k.lead,
           public.reminder_target(sc.conference_id, k.rtype) AS target
    FROM public.saved_conferences sc
    JOIN public.conferences c ON c.id = sc.conference_id AND c.archived = FALSE
     AND (c.abstract_deadline >= current_date OR c.abstract_opens >= current_date)
    LEFT JOIN public.notification_preferences np ON np.id = sc.user_id
    CROSS JOIN (VALUES ('abstract_deadline', 7), ('abstract_opens', 0)) AS k(rtype, lead)
    WHERE COALESCE(np.auto_remind_abstract, true)
  ),
  ins AS (
    INSERT INTO public.user_reminders AS ur
      (user_id, conference_id, reminder_type, lead_time_days, target_date, scheduled_for, status, source)
    SELECT w.user_id, w.conference_id, w.rtype, w.lead, w.target, GREATEST(w.target - w.lead, current_date),
           'scheduled', 'auto'
    FROM wanted w WHERE w.target IS NOT NULL
    ON CONFLICT (user_id, conference_id, reminder_type, lead_time_days) DO UPDATE
      SET target_date = EXCLUDED.target_date, scheduled_for = EXCLUDED.scheduled_for,
          status = 'scheduled', updated_at = now()
      WHERE ur.source = 'auto' AND ur.status = 'cancelled'
    RETURNING 1
  )
  SELECT count(*) FROM ins INTO v_created;
  RETURN QUERY SELECT v_updated, v_cancelled, v_created;
END $$;
REVOKE ALL ON FUNCTION public.resync_auto_reminders() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.resync_auto_reminders() TO service_role;

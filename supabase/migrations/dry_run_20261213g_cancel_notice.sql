-- GENERATED from 20261213000006_cancel_notice.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes (migration text below is byte-identical to the file).
-- Run as the applier role (postgres). Fixtures: two 'dryrun://d3t2g/...' live conferences inside this transaction,
-- rolled back with it. Asserts: the CHECK rejects '' and 301 characters and accepts 300; directory_events keeps every
-- earlier column (name, type, position) and gains may_be_cancelled as its LAST column; security_invoker and grants
-- unchanged (anon no SELECT, authenticated SELECT); as authenticated, may_be_cancelled = true for the flagged row and
-- false for the other; as anon, event_preview() carries may_be_cancelled true / false, never the notice text, and its
-- signature / grants are unchanged; running the migration body twice is harmless (idempotent).

BEGIN;

-- snapshot of the view's columns BEFORE the migration (asserted unchanged below)
CREATE TEMP TABLE t_before AS
  SELECT a.attnum, a.attname::text AS attname, format_type(a.atttypid, a.atttypmod) AS typ
    FROM pg_attribute a
   WHERE a.attrelid = 'public.directory_events'::regclass AND a.attnum > 0 AND NOT a.attisdropped;

-- ============================================================
-- D3-T2 (A) cancellation notices -- 2026-12-13. Owner (2026-12-13): "a notice banner never archives. The event stays
-- live, is flagged, and is listed in the nightly report for the owner. While flagged, its event page shows 'This event
-- may have been cancelled - check the organiser's site' (and the directory card a small 'May be cancelled' tag)."
--   1. public.conferences.cancel_notice text NULL, CHECK 1..300 characters. NULL = no notice. Written only by the
--      scraper (service role); the website only reads it (authenticated: the existing table grant + RLS policy, no
--      grant or policy change here).
--   2. directory_events gains may_be_cancelled boolean (= cancel_notice IS NOT NULL) as its LAST column (CREATE OR
--      REPLACE VIEW can only append). Every other column, the security_invoker option and the grants are those of
--      20261212000001 (checked against pg_get_viewdef on the live database 2026-12-13); the notice TEXT is not exposed.
--   3. event_preview(id) (anon definer teaser) gains the key may_be_cancelled (boolean). It returns jsonb, so the
--      signature is unchanged; body otherwise = 20261205000005. No other conferences column is exposed.
-- Idempotent. No BEGIN/COMMIT (the applier wraps). Rollback: 20261213000006_cancel_notice_rollback.sql.
-- Dry run: dry_run_20261213g_cancel_notice.sql.
-- Apply: cd medconf-scraper && ./.venv/bin/python apply_migration.py ../supabase/migrations/20261213000006_cancel_notice.sql
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- 1. column + CHECK
ALTER TABLE public.conferences ADD COLUMN IF NOT EXISTS cancel_notice text NULL;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint
                  WHERE conrelid = 'public.conferences'::regclass AND conname = 'conferences_cancel_notice_len') THEN
    ALTER TABLE public.conferences
      ADD CONSTRAINT conferences_cancel_notice_len
      CHECK (cancel_notice IS NULL OR char_length(cancel_notice) BETWEEN 1 AND 300);
  END IF;
END $$;

COMMENT ON COLUMN public.conferences.cancel_notice IS
  'Cancellation / postponement notice text found on the event''s own page (<= 300 chars). NULL = no notice. Written only '
  'by the scraper (service role). A notice never archives the row: the event stays live, is flagged (directory_events.'
  'may_be_cancelled, event_preview.may_be_cancelled) and is listed in the nightly report. Migration 20261213000006.';

-- 2. directory_events: + may_be_cancelled (last column)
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
  (c.cancel_notice IS NOT NULL) AS may_be_cancelled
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

-- 3. event_preview: + may_be_cancelled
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
    'description_excerpt', NULLIF(left(btrim(regexp_replace(COALESCE(c.description, ''), '\s+', ' ', 'g')), 300), ''),
    'may_be_cancelled', (c.cancel_notice IS NOT NULL)   -- 20261213000006: a flag only, never the notice text
  )
  FROM public.conferences c
  LEFT JOIN public.scraper_sources s ON s.id = c.source_id
  WHERE c.id = p_id AND c.archived = FALSE;
$$;

REVOKE ALL ON FUNCTION public.event_preview(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.event_preview(integer) TO anon, authenticated;

-- idempotency: the body again (minus its header), must not fail
ALTER TABLE public.conferences ADD COLUMN IF NOT EXISTS cancel_notice text NULL;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint
                  WHERE conrelid = 'public.conferences'::regclass AND conname = 'conferences_cancel_notice_len') THEN
    ALTER TABLE public.conferences
      ADD CONSTRAINT conferences_cancel_notice_len
      CHECK (cancel_notice IS NULL OR char_length(cancel_notice) BETWEEN 1 AND 300);
  END IF;
END $$;

COMMENT ON COLUMN public.conferences.cancel_notice IS
  'Cancellation / postponement notice text found on the event''s own page (<= 300 chars). NULL = no notice. Written only '
  'by the scraper (service role). A notice never archives the row: the event stays live, is flagged (directory_events.'
  'may_be_cancelled, event_preview.may_be_cancelled) and is listed in the nightly report. Migration 20261213000006.';

-- 2. directory_events: + may_be_cancelled (last column)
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
  (c.cancel_notice IS NOT NULL) AS may_be_cancelled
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

-- 3. event_preview: + may_be_cancelled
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
    'description_excerpt', NULLIF(left(btrim(regexp_replace(COALESCE(c.description, ''), '\s+', ' ', 'g')), 300), ''),
    'may_be_cancelled', (c.cancel_notice IS NOT NULL)   -- 20261213000006: a flag only, never the notice text
  )
  FROM public.conferences c
  LEFT JOIN public.scraper_sources s ON s.id = c.source_id
  WHERE c.id = p_id AND c.archived = FALSE;
$$;

REVOKE ALL ON FUNCTION public.event_preview(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.event_preview(integer) TO anon, authenticated;

CREATE TEMP TABLE t_ev (tag text PRIMARY KEY, id integer);
INSERT INTO public.conferences
  (conference_name, source_url, start_date, end_date, city, event_format, event_type, is_on_demand, archived, cancel_notice) VALUES
  ('DRYRUN D3T2G flagged', 'dryrun://d3t2g/flag', current_date + 30, current_date + 31, 'York', 'in_person', 'conference', false, false,
   'SECRET-NOTICE-TEXT: this meeting has been cancelled'),
  ('DRYRUN D3T2G plain',   'dryrun://d3t2g/plain', current_date + 30, current_date + 31, 'Hull', 'in_person', 'conference', false, false,
   NULL);
INSERT INTO t_ev SELECT substr(source_url, 16), id FROM public.conferences WHERE source_url LIKE 'dryrun://d3t2g/%';
GRANT SELECT ON t_ev TO authenticated, anon;

DO $$
DECLARE
  e_flag  integer := (SELECT id FROM t_ev WHERE tag = 'flag');
  e_plain integer := (SELECT id FROM t_ev WHERE tag = 'plain');
  n_before int := (SELECT count(*) FROM t_before);
  v_flag boolean; v_plain boolean; p_flag jsonb; p_plain jsonb; last_col text; last_typ text; n_after int;
BEGIN
  IF e_flag IS NULL OR e_plain IS NULL THEN RAISE EXCEPTION 'FAIL: fixtures missing'; END IF;

  -- CHECK: '' and 301 characters rejected, 300 accepted
  BEGIN
    UPDATE public.conferences SET cancel_notice = '' WHERE id = e_plain;
    RAISE EXCEPTION 'FAIL: empty notice accepted';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  BEGIN
    UPDATE public.conferences SET cancel_notice = repeat('x', 301) WHERE id = e_plain;
    RAISE EXCEPTION 'FAIL: 301-character notice accepted';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  UPDATE public.conferences SET cancel_notice = repeat('x', 300) WHERE id = e_plain;
  UPDATE public.conferences SET cancel_notice = NULL WHERE id = e_plain;

  -- view shape: every earlier column unchanged, may_be_cancelled appended last
  IF EXISTS (SELECT 1 FROM t_before b
              LEFT JOIN pg_attribute a ON a.attrelid = 'public.directory_events'::regclass AND a.attnum = b.attnum
             WHERE a.attname IS DISTINCT FROM b.attname OR format_type(a.atttypid, a.atttypmod) IS DISTINCT FROM b.typ)
    THEN RAISE EXCEPTION 'FAIL: an existing directory_events column changed'; END IF;
  SELECT count(*) INTO n_after FROM pg_attribute
   WHERE attrelid = 'public.directory_events'::regclass AND attnum > 0 AND NOT attisdropped;
  SELECT attname, format_type(atttypid, atttypmod) INTO last_col, last_typ FROM pg_attribute
   WHERE attrelid = 'public.directory_events'::regclass AND attnum > 0 AND NOT attisdropped ORDER BY attnum DESC LIMIT 1;
  IF n_after <> n_before + 1 OR last_col <> 'may_be_cancelled' OR last_typ <> 'boolean'
    THEN RAISE EXCEPTION 'FAIL: view shape % cols (before %), last % %', n_after, n_before, last_col, last_typ; END IF;
  IF NOT (SELECT reloptions @> ARRAY['security_invoker=true'] FROM pg_class WHERE oid = 'public.directory_events'::regclass)
    THEN RAISE EXCEPTION 'FAIL: security_invoker lost'; END IF;
  IF has_table_privilege('anon', 'public.directory_events', 'SELECT')
     OR NOT has_table_privilege('authenticated', 'public.directory_events', 'SELECT')
    THEN RAISE EXCEPTION 'FAIL: directory_events grants changed'; END IF;
  IF has_column_privilege('anon', 'public.directory_events', 'may_be_cancelled', 'SELECT')
    THEN RAISE EXCEPTION 'FAIL: anon can read may_be_cancelled from the view'; END IF;

  -- event_preview signature / grants
  IF pg_get_function_result('public.event_preview(integer)'::regprocedure) <> 'jsonb'
     OR NOT (SELECT prosecdef FROM pg_proc WHERE oid = 'public.event_preview(integer)'::regprocedure)
     OR NOT has_function_privilege('anon', 'public.event_preview(integer)', 'EXECUTE')
     OR NOT has_function_privilege('authenticated', 'public.event_preview(integer)', 'EXECUTE')
    THEN RAISE EXCEPTION 'FAIL: event_preview signature / definer / grants changed'; END IF;

  -- authenticated reads the view
  PERFORM set_config('request.jwt.claims', json_build_object('role', 'authenticated')::text, true);
  SET LOCAL ROLE authenticated;
  SELECT d.may_be_cancelled INTO v_flag  FROM public.directory_events d WHERE d.id = e_flag;
  SELECT d.may_be_cancelled INTO v_plain FROM public.directory_events d WHERE d.id = e_plain;
  RESET ROLE;
  IF v_flag IS DISTINCT FROM TRUE  THEN RAISE EXCEPTION 'FAIL: flagged row may_be_cancelled = % (expected true)', v_flag; END IF;
  IF v_plain IS DISTINCT FROM FALSE THEN RAISE EXCEPTION 'FAIL: plain row may_be_cancelled = % (expected false)', v_plain; END IF;

  -- anon reads only the teaser RPC
  PERFORM set_config('request.jwt.claims', json_build_object('role', 'anon')::text, true);
  SET LOCAL ROLE anon;
  p_flag  := public.event_preview(e_flag);
  p_plain := public.event_preview(e_plain);
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', '', true);
  IF (p_flag -> 'may_be_cancelled') IS DISTINCT FROM 'true'::jsonb
    THEN RAISE EXCEPTION 'FAIL: event_preview flagged = %', p_flag -> 'may_be_cancelled'; END IF;
  IF (p_plain -> 'may_be_cancelled') IS DISTINCT FROM 'false'::jsonb
    THEN RAISE EXCEPTION 'FAIL: event_preview plain = %', p_plain -> 'may_be_cancelled'; END IF;
  IF p_flag::text LIKE '%SECRET-NOTICE-TEXT%' OR p_flag ? 'cancel_notice'
    THEN RAISE EXCEPTION 'FAIL: event_preview leaks the notice text'; END IF;
  IF (SELECT count(*) FROM jsonb_object_keys(p_flag)) <> 17
    THEN RAISE EXCEPTION 'FAIL: event_preview has % keys (expected 17)', (SELECT count(*) FROM jsonb_object_keys(p_flag)); END IF;

  RAISE NOTICE 'D3T2G OK: view % -> % columns, last %; flagged % / plain %; preview flagged % / plain %',
    n_before, n_after, last_col, v_flag, v_plain, p_flag -> 'may_be_cancelled', p_plain -> 'may_be_cancelled';
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;

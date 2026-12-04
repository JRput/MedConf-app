-- GENERATED from 20261205000000_auto_reminders.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes.
-- Run as a role that can read every table and write auth.users (the applier / postgres).
-- Test user: a TEMPORARY row inserted into auth.users INSIDE this transaction (rolled back with it);
-- test events are synthetic conferences inserted inside the transaction too. No real row is read or changed
-- except that resync_auto_reminders() looks at every scheduled auto row (none exist before this migration).
-- Covers: B9 (existing manual rows unchanged), B1, B2, B3, B4, B5, archived / past-target / on-demand / course,
-- view column, facet key, grants.

BEGIN;

-- ===== B9 snapshot before the migration =====
CREATE TEMP TABLE pre_reminders AS
  SELECT id, user_id, conference_id, reminder_type, lead_time_days, target_date, scheduled_for, status FROM public.user_reminders;

-- ===== 20261205000000_auto_reminders.sql =====
-- ============================================================
-- Auto-reminders on save (UX Brief B, section 1/2/4) -- 2026-12-05
--   1. notification_preferences: auto_remind_abstract / _early_bird / _start (default true; no row = all true)
--   2. user_reminders.source ('manual' | 'auto', default 'manual') + index (status, source, scheduled_for)
--   3. public.reminder_target(conference, type)   the ONE home of the target-date rules
--      public.auto_reminders_for_save(user, conference)   creates/updates the auto rows (SECURITY DEFINER)
--      public.resync_auto_reminders()   daily: moves / cancels scheduled auto rows when dates change
--   4. triggers on saved_conferences: INSERT -> create auto reminders, DELETE -> cancel scheduled auto ones
--   5. directory_events.next_early_bird_deadline + directory_facets(p_early_bird_soon, facet early_bird_soon)
--      + directory_relevance_ids(p_early_bird_soon) so Relevance sort and the filter agree (19 parameters)
-- Rules (reminder_target): event archived -> NULL.
--   abstract_deadline      = abstract_deadline when abstract_open IS TRUE and it is after today (lead 7)
--   registration_deadline  = MIN(pricing_tiers.early_bird_deadline) after today (lead 7)
--   conference_start       = start_date after today (lead 3); an event WITH course_sessions uses the next
--                            future session start instead (none left -> NULL); on-demand events -> NULL
--   scheduled_for = GREATEST(target - lead, today): if the lead date has passed but the target has not,
--   the reminder fires on the next run; a past or missing target creates nothing.
-- Access: all new functions are EXECUTE service_role only (triggers run as the definer); anon gets
-- nothing new; user_reminders RLS unchanged (owner-only). No BEGIN/COMMIT (the applier wraps).
-- Rollback: 20261205000000_rollback.sql. Checks: 20261205000000_checks.txt.
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- ------------------------------------------------------------
-- 1. preferences
-- ------------------------------------------------------------
ALTER TABLE public.notification_preferences
  ADD COLUMN IF NOT EXISTS auto_remind_abstract    boolean NOT NULL DEFAULT true,
  ADD COLUMN IF NOT EXISTS auto_remind_early_bird  boolean NOT NULL DEFAULT true,
  ADD COLUMN IF NOT EXISTS auto_remind_start       boolean NOT NULL DEFAULT true;

-- ------------------------------------------------------------
-- 2. user_reminders.source
-- ------------------------------------------------------------
-- Existing rows take the default 'manual' (acceptance B9).
ALTER TABLE public.user_reminders
  ADD COLUMN IF NOT EXISTS source text NOT NULL DEFAULT 'manual';
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint
                 WHERE conname = 'user_reminders_source_check' AND conrelid = 'public.user_reminders'::regclass) THEN
    ALTER TABLE public.user_reminders
      ADD CONSTRAINT user_reminders_source_check CHECK (source IN ('manual','auto'));
  END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_user_reminders_status_source_scheduled
  ON public.user_reminders (status, source, scheduled_for);

-- ------------------------------------------------------------
-- 3a. reminder_target: the single definition of "what date is this reminder about"
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.reminder_target(p_conference integer, p_type text)
RETURNS date
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
  SELECT CASE p_type
    WHEN 'abstract_deadline' THEN
      CASE WHEN c.abstract_open IS TRUE AND c.abstract_deadline > current_date
           THEN c.abstract_deadline END
    WHEN 'registration_deadline' THEN
      (SELECT MIN(pt.early_bird_deadline) FROM public.pricing_tiers pt
        WHERE pt.conference_id = c.id AND pt.early_bird_deadline > current_date)
    WHEN 'conference_start' THEN
      CASE
        WHEN c.is_on_demand IS TRUE THEN NULL
        WHEN EXISTS (SELECT 1 FROM public.course_sessions cs WHERE cs.course_id = c.id)
          THEN (SELECT MIN(cs.start_date) FROM public.course_sessions cs
                 WHERE cs.course_id = c.id AND cs.start_date > current_date)
        WHEN c.start_date > current_date THEN c.start_date
      END
  END
  FROM public.conferences c
  WHERE c.id = p_conference AND c.archived = FALSE;
$$;
REVOKE ALL ON FUNCTION public.reminder_target(integer, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.reminder_target(integer, text) TO service_role;

-- ------------------------------------------------------------
-- 3b. auto_reminders_for_save
-- ------------------------------------------------------------
-- Returns the number of auto rows created or updated. A row that already exists with source='manual'
-- (same user, event, type, lead) is never touched. An 'auto' row is re-targeted; one cancelled by an
-- earlier unsave goes back to 'scheduled'; a 'sent' one stays sent.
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

-- ------------------------------------------------------------
-- 3c. resync_auto_reminders (daily, before fire_reminders)
-- ------------------------------------------------------------
-- Same rules through reminder_target. Scheduled auto rows only. Target changed -> target_date and
-- scheduled_for move; target gone (date removed, call closed, event archived) -> cancelled.
CREATE OR REPLACE FUNCTION public.resync_auto_reminders()
RETURNS TABLE(updated integer, cancelled integer)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
DECLARE
  v_updated integer := 0;
  v_cancelled integer := 0;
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
  RETURN QUERY SELECT v_updated, v_cancelled;
END $$;
REVOKE ALL ON FUNCTION public.resync_auto_reminders() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.resync_auto_reminders() TO service_role;

-- ------------------------------------------------------------
-- 4. triggers on saved_conferences
-- ------------------------------------------------------------
-- A failure inside the reminder logic must never block a save: it is logged as a WARNING instead.
CREATE OR REPLACE FUNCTION public.saved_conferences_after_insert()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
BEGIN
  BEGIN
    PERFORM public.auto_reminders_for_save(NEW.user_id, NEW.conference_id);
  EXCEPTION WHEN OTHERS THEN
    RAISE WARNING 'auto_reminders_for_save failed for user %, conference %: %', NEW.user_id, NEW.conference_id, SQLERRM;
  END;
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.saved_conferences_after_insert() FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE FUNCTION public.saved_conferences_after_delete()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
BEGIN
  UPDATE public.user_reminders
     SET status = 'cancelled', updated_at = now()
   WHERE user_id = OLD.user_id AND conference_id = OLD.conference_id
     AND source = 'auto' AND status = 'scheduled';
  RETURN OLD;
END $$;
REVOKE ALL ON FUNCTION public.saved_conferences_after_delete() FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS saved_conferences_auto_reminders_ins ON public.saved_conferences;
CREATE TRIGGER saved_conferences_auto_reminders_ins
  AFTER INSERT ON public.saved_conferences
  FOR EACH ROW EXECUTE FUNCTION public.saved_conferences_after_insert();

DROP TRIGGER IF EXISTS saved_conferences_auto_reminders_del ON public.saved_conferences;
CREATE TRIGGER saved_conferences_auto_reminders_del
  AFTER DELETE ON public.saved_conferences
  FOR EACH ROW EXECUTE FUNCTION public.saved_conferences_after_delete();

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
  eb.next_early_bird_deadline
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
      SELECT coalesce(region, 'unspecified') AS k, count(*) AS cnt FROM f
      WHERE ok_format AND ok_type AND ok_country AND ok_society AND ok_cpd
        AND ok_scope AND ok_cname AND ok_band AND ok_nc AND ok_eb
      GROUP BY 1) x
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

-- ===== asserts =====
-- B9: every pre-existing row is still there, unchanged, and manual.
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM public.user_reminders WHERE source <> 'manual') THEN RAISE EXCEPTION 'B9 FAIL: non-manual row after migration'; END IF;
  IF EXISTS (
    SELECT 1 FROM pre_reminders p LEFT JOIN public.user_reminders r ON r.id = p.id
    WHERE r.id IS NULL OR (r.user_id, r.conference_id, r.reminder_type, r.lead_time_days, r.target_date, r.scheduled_for, r.status)
          IS DISTINCT FROM (p.user_id, p.conference_id, p.reminder_type, p.lead_time_days, p.target_date, p.scheduled_for, p.status)
  ) THEN RAISE EXCEPTION 'B9 FAIL: an existing reminder changed'; END IF;
  IF (SELECT count(*) FROM public.user_reminders) <> (SELECT count(*) FROM pre_reminders) THEN RAISE EXCEPTION 'B9 FAIL: row count changed'; END IF;
END $$;

-- grants: nothing new for anon / authenticated
DO $$
DECLARE f text;
BEGIN
  FOREACH f IN ARRAY ARRAY[
    'public.reminder_target(integer,text)',
    'public.auto_reminders_for_save(uuid,integer)',
    'public.resync_auto_reminders()',
    'public.saved_conferences_after_insert()',
    'public.saved_conferences_after_delete()'] LOOP
    IF has_function_privilege('anon', f, 'EXECUTE') OR has_function_privilege('authenticated', f, 'EXECUTE')
       OR has_function_privilege('public', f, 'EXECUTE') THEN
      RAISE EXCEPTION 'GRANT FAIL: % executable by anon/authenticated/public', f;
    END IF;
  END LOOP;
  IF NOT (has_function_privilege('service_role','public.auto_reminders_for_save(uuid,integer)','EXECUTE')
          AND has_function_privilege('service_role','public.resync_auto_reminders()','EXECUTE')
          AND has_function_privilege('service_role','public.reminder_target(integer,text)','EXECUTE')) THEN
    RAISE EXCEPTION 'GRANT FAIL: service_role cannot execute';
  END IF;
  IF has_function_privilege('anon','public.directory_facets(text,date,date,text[],text[],text[],text[],text,text,text[],boolean,boolean,boolean,text,text[],text,boolean)','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.directory_facets(text,date,date,text[],text[],text[],text[],text,text,text[],boolean,boolean,boolean,text,text[],text,boolean)','EXECUTE') THEN
    RAISE EXCEPTION 'GRANT FAIL: directory_facets';
  END IF;
  IF has_table_privilege('anon','public.directory_events','SELECT') THEN RAISE EXCEPTION 'GRANT FAIL: anon reads directory_events'; END IF;
END $$;

-- fixtures
CREATE TEMP TABLE t_u (id uuid);
INSERT INTO t_u VALUES (gen_random_uuid());
INSERT INTO auth.users (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u;

CREATE TEMP TABLE t_ev (tag text PRIMARY KEY, id int);
-- E1 open abstract call 20 days out; E2 early bird in 5 days (+ one later, one past); E3 for the all-off case;
-- E4 for unsave; E5 archived; E6 everything already past; E7 course with sessions; E8 on-demand.
INSERT INTO public.conferences (conference_name, source_url, start_date, abstract_open, abstract_deadline, is_on_demand, archived, event_type) VALUES
  ('DRYRUN E1 abstracts', 'dryrun://b/e1', current_date + 100, true,  current_date + 20, false, false, 'conference'),
  ('DRYRUN E2 early bird', 'dryrun://b/e2', current_date + 100, false, NULL,              false, false, 'conference'),
  ('DRYRUN E3 prefs off',  'dryrun://b/e3', current_date + 100, true,  current_date + 20, false, false, 'conference'),
  ('DRYRUN E4 unsave',     'dryrun://b/e4', current_date + 100, true,  current_date + 20, false, false, 'conference'),
  ('DRYRUN E5 archived',   'dryrun://b/e5', current_date + 100, true,  current_date + 20, false, true,  'conference'),
  ('DRYRUN E6 past',       'dryrun://b/e6', current_date - 5,   true,  current_date - 1,  false, false, 'conference'),
  ('DRYRUN E7 course',     'dryrun://b/e7', current_date + 10,  false, NULL,              false, false, 'course'),
  ('DRYRUN E8 on demand',  'dryrun://b/e8', current_date + 30,  false, NULL,              true,  false, 'conference');
INSERT INTO t_ev SELECT right(source_url, 2), id FROM public.conferences WHERE source_url LIKE 'dryrun://b/e%';
INSERT INTO public.pricing_tiers (conference_id, tier_label, price_gbp, is_early_bird, early_bird_deadline)
SELECT (SELECT id FROM t_ev WHERE tag='e2'), 'Early bird', 100, true, current_date + 5
UNION ALL SELECT (SELECT id FROM t_ev WHERE tag='e2'), 'Later early bird', 120, true, current_date + 30
UNION ALL SELECT (SELECT id FROM t_ev WHERE tag='e2'), 'Past early bird', 90, true, current_date - 3
UNION ALL SELECT (SELECT id FROM t_ev WHERE tag='e3'), 'Early bird', 100, true, current_date + 5
UNION ALL SELECT (SELECT id FROM t_ev WHERE tag='e6'), 'Early bird', 100, true, current_date - 2;
INSERT INTO public.course_sessions (course_id, start_date) VALUES
  ((SELECT id FROM t_ev WHERE tag='e7'), current_date - 5),
  ((SELECT id FROM t_ev WHERE tag='e7'), current_date + 20),
  ((SELECT id FROM t_ev WHERE tag='e7'), current_date + 50);

-- B1 + B2 (no preferences row = all three on)
INSERT INTO public.saved_conferences (user_id, conference_id) SELECT (SELECT id FROM t_u), id FROM t_ev WHERE tag IN ('e1','e2');
DO $$
DECLARE u uuid := (SELECT id FROM t_u); e1 int := (SELECT id FROM t_ev WHERE tag='e1'); e2 int := (SELECT id FROM t_ev WHERE tag='e2');
BEGIN
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=e1 AND reminder_type='abstract_deadline' AND source='auto'
        AND lead_time_days=7 AND status='scheduled' AND target_date=current_date+20 AND scheduled_for=current_date+13) <> 1
    THEN RAISE EXCEPTION 'B1 FAIL: abstract_deadline auto reminder'; END IF;
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=e1 AND reminder_type='conference_start' AND source='auto'
        AND lead_time_days=3 AND scheduled_for=current_date+97) <> 1 THEN RAISE EXCEPTION 'B1 FAIL: conference_start auto reminder'; END IF;
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=e1) <> 2 THEN RAISE EXCEPTION 'B1 FAIL: expected 2 rows (no tiers => no early bird)'; END IF;
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=e2 AND reminder_type='registration_deadline' AND source='auto'
        AND lead_time_days=7 AND target_date=current_date+5 AND scheduled_for=current_date AND status='scheduled') <> 1
    THEN RAISE EXCEPTION 'B2 FAIL: registration_deadline (earliest FUTURE early bird, scheduled today)'; END IF;
  IF EXISTS (SELECT 1 FROM public.user_reminders WHERE user_id=u AND conference_id=e2 AND reminder_type='abstract_deadline')
    THEN RAISE EXCEPTION 'B1 FAIL: abstract reminder for a closed call'; END IF;
END $$;

-- B3: all three preferences off -> nothing
INSERT INTO public.notification_preferences (id, auto_remind_abstract, auto_remind_early_bird, auto_remind_start)
  SELECT id, false, false, false FROM t_u
  ON CONFLICT (id) DO UPDATE SET auto_remind_abstract=false, auto_remind_early_bird=false, auto_remind_start=false;
INSERT INTO public.saved_conferences (user_id, conference_id) SELECT (SELECT id FROM t_u), id FROM t_ev WHERE tag='e3';
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM public.user_reminders WHERE user_id=(SELECT id FROM t_u) AND conference_id=(SELECT id FROM t_ev WHERE tag='e3'))
    THEN RAISE EXCEPTION 'B3 FAIL: reminders created with all preferences off'; END IF;
END $$;
-- one preference back on: only future saves are affected (E3 stays empty, E4 gets abstract only)
UPDATE public.notification_preferences SET auto_remind_abstract = true WHERE id = (SELECT id FROM t_u);
-- pre-existing manual rows for E4: same key as the auto abstract row, and one on a different key
INSERT INTO public.user_reminders (user_id, conference_id, reminder_type, lead_time_days, target_date, scheduled_for, status, source) VALUES
  ((SELECT id FROM t_u), (SELECT id FROM t_ev WHERE tag='e4'), 'abstract_deadline', 7,  current_date + 18, current_date + 11, 'scheduled', 'manual'),
  ((SELECT id FROM t_u), (SELECT id FROM t_ev WHERE tag='e4'), 'conference_start',  14, current_date + 100, current_date + 86, 'scheduled', 'manual');
INSERT INTO public.saved_conferences (user_id, conference_id) SELECT (SELECT id FROM t_u), id FROM t_ev WHERE tag='e4';
DO $$
DECLARE u uuid := (SELECT id FROM t_u); e3 int := (SELECT id FROM t_ev WHERE tag='e3'); e4 int := (SELECT id FROM t_ev WHERE tag='e4');
BEGIN
  IF EXISTS (SELECT 1 FROM public.user_reminders WHERE user_id=u AND conference_id=e3) THEN RAISE EXCEPTION 'B3 FAIL: toggling a preference back on changed an earlier save'; END IF;
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=e4 AND source='auto') <> 0
    THEN RAISE EXCEPTION 'B3/B4 FAIL: only abstract is on and its key is held by a manual row, so no auto row expected'; END IF;
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=e4 AND reminder_type='abstract_deadline' AND source='manual'
        AND target_date=current_date+18 AND scheduled_for=current_date+11 AND status='scheduled') <> 1
    THEN RAISE EXCEPTION 'B9 FAIL: manual row on the auto key was modified'; END IF;
END $$;
-- all on again, re-save E4 (delete + insert) to get auto rows next to the manual ones
UPDATE public.notification_preferences SET auto_remind_early_bird = true, auto_remind_start = true WHERE id = (SELECT id FROM t_u);
DELETE FROM public.saved_conferences WHERE user_id=(SELECT id FROM t_u) AND conference_id=(SELECT id FROM t_ev WHERE tag='e4');
INSERT INTO public.saved_conferences (user_id, conference_id) SELECT (SELECT id FROM t_u), id FROM t_ev WHERE tag='e4';
DO $$
DECLARE u uuid := (SELECT id FROM t_u); e4 int := (SELECT id FROM t_ev WHERE tag='e4');
BEGIN
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=e4 AND source='auto' AND status='scheduled') <> 1
    THEN RAISE EXCEPTION 'B4 setup FAIL: expected exactly the auto conference_start row (abstract key is manual)'; END IF;
END $$;
-- B4: unsave cancels auto, leaves manual
DELETE FROM public.saved_conferences WHERE user_id=(SELECT id FROM t_u) AND conference_id=(SELECT id FROM t_ev WHERE tag='e4');
DO $$
DECLARE u uuid := (SELECT id FROM t_u); e4 int := (SELECT id FROM t_ev WHERE tag='e4');
BEGIN
  IF EXISTS (SELECT 1 FROM public.user_reminders WHERE user_id=u AND conference_id=e4 AND source='auto' AND status <> 'cancelled')
    THEN RAISE EXCEPTION 'B4 FAIL: auto reminder not cancelled on unsave'; END IF;
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=e4 AND source='manual' AND status='scheduled') <> 2
    THEN RAISE EXCEPTION 'B4/B9 FAIL: manual reminders touched by unsave'; END IF;
END $$;
-- re-save revives the cancelled auto row (same key), no duplicate
INSERT INTO public.saved_conferences (user_id, conference_id) SELECT (SELECT id FROM t_u), id FROM t_ev WHERE tag='e4';
DO $$ BEGIN
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=(SELECT id FROM t_u) AND conference_id=(SELECT id FROM t_ev WHERE tag='e4') AND source='auto' AND status='scheduled') <> 1
    THEN RAISE EXCEPTION 'B4 FAIL: re-save did not revive the cancelled auto row'; END IF;
END $$;

-- archived / past target / on-demand / course
INSERT INTO public.saved_conferences (user_id, conference_id) SELECT (SELECT id FROM t_u), id FROM t_ev WHERE tag IN ('e5','e6','e7','e8');
DO $$
DECLARE u uuid := (SELECT id FROM t_u);
BEGIN
  IF EXISTS (SELECT 1 FROM public.user_reminders WHERE user_id=u AND conference_id=(SELECT id FROM t_ev WHERE tag='e5')) THEN RAISE EXCEPTION 'FAIL: archived event got a reminder'; END IF;
  IF EXISTS (SELECT 1 FROM public.user_reminders WHERE user_id=u AND conference_id=(SELECT id FROM t_ev WHERE tag='e6')) THEN RAISE EXCEPTION 'FAIL: past targets got a reminder'; END IF;
  IF EXISTS (SELECT 1 FROM public.user_reminders WHERE user_id=u AND conference_id=(SELECT id FROM t_ev WHERE tag='e8')) THEN RAISE EXCEPTION 'FAIL: on-demand event got a start reminder'; END IF;
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=(SELECT id FROM t_ev WHERE tag='e7')
        AND reminder_type='conference_start' AND target_date=current_date+20 AND scheduled_for=current_date+17 AND source='auto') <> 1
    THEN RAISE EXCEPTION 'FAIL: course start must be the next future session'; END IF;
END $$;

-- B5: a moved abstract deadline moves the scheduled reminder; a closed call cancels it
UPDATE public.conferences SET abstract_deadline = current_date + 40 WHERE id = (SELECT id FROM t_ev WHERE tag='e1');
SELECT * FROM public.resync_auto_reminders();
DO $$ BEGIN
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=(SELECT id FROM t_u) AND conference_id=(SELECT id FROM t_ev WHERE tag='e1')
        AND reminder_type='abstract_deadline' AND target_date=current_date+40 AND scheduled_for=current_date+33 AND status='scheduled') <> 1
    THEN RAISE EXCEPTION 'B5 FAIL: scheduled_for did not move'; END IF;
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=(SELECT id FROM t_u) AND conference_id=(SELECT id FROM t_ev WHERE tag='e4')
        AND source='manual' AND status='scheduled') <> 2 THEN RAISE EXCEPTION 'B5/B9 FAIL: resync touched manual rows'; END IF;
END $$;
UPDATE public.conferences SET abstract_open = false WHERE id = (SELECT id FROM t_ev WHERE tag='e1');
UPDATE public.conferences SET archived = true WHERE id = (SELECT id FROM t_ev WHERE tag='e2');
SELECT * FROM public.resync_auto_reminders();
DO $$ BEGIN
  IF (SELECT status FROM public.user_reminders WHERE user_id=(SELECT id FROM t_u) AND conference_id=(SELECT id FROM t_ev WHERE tag='e1') AND reminder_type='abstract_deadline') <> 'cancelled'
    THEN RAISE EXCEPTION 'B5 FAIL: closed call not cancelled'; END IF;
  IF EXISTS (SELECT 1 FROM public.user_reminders WHERE user_id=(SELECT id FROM t_u) AND conference_id=(SELECT id FROM t_ev WHERE tag='e2') AND source='auto' AND status <> 'cancelled')
    THEN RAISE EXCEPTION 'B5 FAIL: archived event reminders not cancelled'; END IF;
END $$;
UPDATE public.conferences SET archived = false WHERE id = (SELECT id FROM t_ev WHERE tag='e2');

-- view column and facet (B7 support)
DO $$
DECLARE n_view int; n_facet int; n_sum int;
BEGIN
  IF (SELECT next_early_bird_deadline FROM public.directory_events WHERE id=(SELECT id FROM t_ev WHERE tag='e2')) IS DISTINCT FROM current_date + 5
    THEN RAISE EXCEPTION 'view FAIL: next_early_bird_deadline must be the earliest tier date >= today'; END IF;
  IF (SELECT next_early_bird_deadline FROM public.directory_events WHERE id=(SELECT id FROM t_ev WHERE tag='e6')) IS NOT NULL
    THEN RAISE EXCEPTION 'view FAIL: past early bird must give NULL'; END IF;
  SELECT count(*) INTO n_view FROM public.directory_events
    WHERE is_non_clinical = false AND next_early_bird_deadline BETWEEN current_date AND current_date + 14;
  n_facet := (public.directory_facets()->>'early_bird_soon')::int;
  SELECT sum(value::int) INTO n_sum FROM jsonb_each_text(public.directory_facets(p_early_bird_soon => true)->'format');
  IF n_view < 2 OR n_facet <> n_view OR n_sum <> n_view THEN RAISE EXCEPTION 'facet FAIL: early_bird_soon % / view % / filtered sum %', n_facet, n_view, n_sum; END IF;
  IF (SELECT sum(value::int) FROM jsonb_each_text(public.directory_facets()->'format'))
     <> (SELECT count(*) FROM public.directory_events WHERE is_non_clinical = false)
    THEN RAISE EXCEPTION 'facet FAIL: default call changed'; END IF;
END $$;

-- relevance RPC: the early-bird filter returns only rows inside the window, and they are all in the list
DO $$
DECLARE n_bad int; n_hit int; n_win int;
BEGIN
  SELECT count(*) INTO n_hit FROM public.directory_relevance_ids('dryrun', p_early_bird_soon => true);
  IF n_hit <> 2 THEN RAISE EXCEPTION 'relevance FAIL: expected exactly E2 and E3 (the two events with an early bird in 5 days) for q=dryrun with the flag, got %', n_hit; END IF;
  SELECT count(*) INTO n_bad FROM public.directory_relevance_ids('dryrun', p_early_bird_soon => true) r
    JOIN public.directory_events d ON d.id = r.id
    WHERE d.next_early_bird_deadline IS NULL OR d.next_early_bird_deadline NOT BETWEEN current_date AND current_date + 14;
  IF n_bad <> 0 THEN RAISE EXCEPTION 'relevance FAIL: row outside the early-bird window'; END IF;
  SELECT count(*) INTO n_win FROM public.directory_relevance_ids('dryrun');
  IF n_win < 5 THEN RAISE EXCEPTION 'relevance FAIL: default call lost rows (%)', n_win; END IF;
  IF (SELECT count(*) FROM pg_proc WHERE pronamespace='public'::regnamespace AND proname='directory_relevance_ids') <> 1
    THEN RAISE EXCEPTION 'relevance FAIL: more than one overload'; END IF;
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;

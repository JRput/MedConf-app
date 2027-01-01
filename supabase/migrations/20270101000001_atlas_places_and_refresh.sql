-- Migration 20270101000001_atlas_places_and_refresh
--
-- 1. Hand-set positions for 10 more places (12 events but San Jose, whose country is corrected on the event) the Atlas could not place (checked 2027-01-01). Pins only: no event changes.
-- 2. The Atlas copy is prepared in the background. Until now a visitor's request rebuilt it when it was older than 10
--    minutes: 7.0 and 7.5 s on 2027-01-01 with 3,500 events, against limits of 8 s (signed in) and 3 s (signed out).
--    Now pg_cron runs atlas_refresh() every 10 minutes and visitors read the ready copy. If the job ever stops:
--      - signed in: the first call after 30 minutes rebuilds, as before;
--      - signed out: the teaser is built from the last copy, whatever its age (0.3 s), and never triggers the long rebuild
--        while a copy exists.
-- Undo: 20270101000001_atlas_places_and_refresh_rollback.sql.

INSERT INTO public.geo_place_overrides (city_key, country, lat, lon, note, place_name, place_country) VALUES
  (public.geo_norm('Fajardo'), 'United States', 18.32579, -65.65238, 'Puerto Rico; GeoNames files it under PR, events store United States', NULL, NULL),
  (public.geo_norm('Umhlanga'), 'South Africa', -29.73333, 31.07083, 'north of Durban', NULL, NULL),
  (public.geo_norm('Torbay'), 'United Kingdom', 50.45222, -3.55694, 'Devon borough, not a town; its centre', NULL, NULL),
  (public.geo_norm('Portmeirion'), 'United Kingdom', 52.9118, -4.1012, 'village, OS grid SH588370', NULL, NULL),
  (public.geo_norm('Hinxton'), 'United Kingdom', 52.0831, 0.1819, 'village, OS grid TL496450', NULL, NULL),
  (public.geo_norm('Mawgan Porth'), 'United Kingdom', 50.4661, -5.0268, 'village, OS grid SW853673', NULL, NULL),
  (public.geo_norm('Sutton Scotney'), 'United Kingdom', 51.1529, -1.3394, 'village, OS grid SU463395', NULL, NULL),
  (public.geo_norm('Glasson'), 'Ireland', 53.4706, -7.8639, 'Co. Westmeath village near Athlone (also spelt Glassan)', NULL, NULL),
  (public.geo_norm('Buenos Aires and Mendoza'), 'Argentina', -34.61315, -58.37723, 'event in two towns: pinned at the first named', 'Buenos Aires', 'Argentina'),
  (public.geo_norm('Edinburgh and Birmingham'), 'United Kingdom', 55.95206, -3.19648, 'event in two towns: pinned at the first named', 'Edinburgh', 'United Kingdom')
ON CONFLICT (city_key, country) DO UPDATE SET lat = EXCLUDED.lat, lon = EXCLUDED.lon, note = EXCLUDED.note,
  place_name = EXCLUDED.place_name, place_country = EXCLUDED.place_country;

-- ------------------------------------------------------------------ the background job
-- The payload is only rewritten when it changed (it is about 3 MB); built_at always moves.
CREATE OR REPLACE FUNCTION public.atlas_cache_put(p_key text, p_payload jsonb)
RETURNS void LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path = public, pg_temp AS $$
BEGIN
  UPDATE atlas_cache SET built_at = now() WHERE key = p_key AND payload = p_payload;
  IF NOT FOUND THEN
    INSERT INTO atlas_cache AS t (key, payload, built_at) VALUES (p_key, p_payload, now())
    ON CONFLICT (key) DO UPDATE SET payload = EXCLUDED.payload, built_at = EXCLUDED.built_at;
  END IF;
END
$$;
REVOKE ALL ON FUNCTION public.atlas_cache_put(text, jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_cache_put(text, jsonb) TO service_role;

CREATE OR REPLACE FUNCTION public.atlas_refresh()
RETURNS void LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp SET timezone = 'UTC' AS $$
DECLARE
  v jsonb;
BEGIN
  -- the same lock as atlas_cache_get('data'): one rebuild at a time, a visitor meanwhile gets the last copy
  IF NOT pg_try_advisory_xact_lock(hashtextextended('atlas_cache:data', 0)) THEN RETURN; END IF;
  v := atlas_data_live();
  PERFORM atlas_cache_put('data', v);
  PERFORM atlas_cache_put('preview', atlas_preview_live(v));
END
$$;
REVOKE ALL ON FUNCTION public.atlas_refresh() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_refresh() TO service_role;

-- ------------------------------------------------------------------ the cache reader
CREATE OR REPLACE FUNCTION public.atlas_cache_get(p_key text)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp SET timezone = 'UTC' AS $$
DECLARE
  c_payload jsonb;
  c_built   timestamptz;
  d_payload jsonb;
  v         jsonb;
  lock_key  bigint := hashtextextended('atlas_cache:' || p_key, 0);
BEGIN
  IF p_key NOT IN ('data', 'preview') THEN
    RAISE EXCEPTION 'unknown atlas cache key';
  END IF;

  SELECT payload, built_at INTO c_payload, c_built FROM atlas_cache WHERE key = p_key;
  IF c_payload IS NOT NULL
     AND c_built > now() - interval '30 minutes'            -- the job refreshes every 10
     AND c_payload->>'generated' = current_date::text THEN
    RETURN c_payload;                                       -- fresh copy
  END IF;

  IF c_payload IS NOT NULL THEN
    -- Stale. A read-only call never rebuilds; while someone else rebuilds, hand out the last copy.
    IF current_setting('transaction_read_only') = 'on' OR NOT pg_try_advisory_xact_lock(lock_key) THEN
      RETURN c_payload;
    END IF;
  ELSE
    -- No copy yet: wait for whoever is building it, then use theirs.
    PERFORM pg_advisory_xact_lock(lock_key);
    SELECT payload INTO c_payload FROM atlas_cache WHERE key = p_key;
    IF c_payload IS NOT NULL AND c_payload->>'generated' = current_date::text THEN
      RETURN c_payload;
    END IF;
  END IF;

  IF p_key = 'data' THEN
    v := atlas_data_live();
  ELSE
    -- signed-out callers have 3 s: never start the long rebuild for them while a copy of the data exists
    SELECT payload INTO d_payload FROM atlas_cache WHERE key = 'data';
    v := atlas_preview_live(COALESCE(d_payload, atlas_cache_get('data')));
  END IF;

  IF current_setting('transaction_read_only') <> 'on' THEN
    PERFORM atlas_cache_put(p_key, v);
  END IF;
  RETURN v;
END
$$;
REVOKE ALL ON FUNCTION public.atlas_cache_get(text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_cache_get(text) TO service_role;

-- ------------------------------------------------------------------ the schedule (UTC)
CREATE EXTENSION IF NOT EXISTS pg_cron WITH SCHEMA pg_catalog;
SELECT cron.schedule('atlas-refresh', '*/10 * * * *', 'SELECT public.atlas_refresh()');
SELECT cron.schedule('atlas-refresh-log-cleanup', '25 3 * * *',
  $$DELETE FROM cron.job_run_details WHERE end_time < now() - interval '7 days'$$);

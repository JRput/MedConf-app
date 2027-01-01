-- Undo of 20270101000001_atlas_places_and_refresh: no background job, the 10-minute reader of 20261224000001/2, no new
-- positions. pg_cron itself stays installed (harmless without jobs).
SELECT cron.unschedule('atlas-refresh');
SELECT cron.unschedule('atlas-refresh-log-cleanup');

CREATE OR REPLACE FUNCTION public.atlas_cache_get(p_key text)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp SET timezone = 'UTC' AS $$
DECLARE
  c_payload jsonb;
  c_built   timestamptz;
  v         jsonb;
  lock_key  bigint := hashtextextended('atlas_cache:' || p_key, 0);
BEGIN
  IF p_key NOT IN ('data', 'preview') THEN
    RAISE EXCEPTION 'unknown atlas cache key';
  END IF;

  SELECT payload, built_at INTO c_payload, c_built FROM atlas_cache WHERE key = p_key;
  IF c_payload IS NOT NULL
     AND c_built > now() - interval '10 minutes'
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
    v := atlas_preview_live(atlas_cache_get('data'));
  END IF;

  IF current_setting('transaction_read_only') <> 'on' THEN
    INSERT INTO atlas_cache AS t (key, payload, built_at) VALUES (p_key, v, now())
    ON CONFLICT (key) DO UPDATE SET payload = EXCLUDED.payload, built_at = EXCLUDED.built_at;
  END IF;
  RETURN v;
END
$$;

DROP FUNCTION IF EXISTS public.atlas_refresh();
DROP FUNCTION IF EXISTS public.atlas_cache_put(text, jsonb);

DELETE FROM public.geo_place_overrides WHERE (city_key, country) IN (
  (public.geo_norm('Fajardo'), 'United States'), (public.geo_norm('Umhlanga'), 'South Africa'),
  (public.geo_norm('Torbay'), 'United Kingdom'), (public.geo_norm('Portmeirion'), 'United Kingdom'),
  (public.geo_norm('Hinxton'), 'United Kingdom'), (public.geo_norm('Mawgan Porth'), 'United Kingdom'),
  (public.geo_norm('Sutton Scotney'), 'United Kingdom'), (public.geo_norm('Glasson'), 'Ireland'),
  (public.geo_norm('Buenos Aires and Mendoza'), 'Argentina'), (public.geo_norm('Edinburgh and Birmingham'), 'United Kingdom'));

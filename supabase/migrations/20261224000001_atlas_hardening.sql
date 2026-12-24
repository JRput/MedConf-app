-- Migration 20261224000001_atlas_hardening — final Atlas review (ticket UX_ROADMAP/kinetic-tickets/ATLAS-A8.md, lens B).
--
-- MEDIUM: atlas_preview() (anon) and atlas_data() (any signed-in account) rebuilt the whole Atlas payload on every
-- call (~0.5 s of database time; the website's 10-minute page cache does not protect a direct RPC call). Both now
-- return a shared copy kept in public.atlas_cache, rebuilt at most once per 10 minutes (and on a new day, so the
-- "upcoming" boundary stays right). One caller rebuilds at a time (advisory lock); the others get the last copy.
-- A read-only call (PostgREST GET) never rebuilds when a copy exists: it gets the last copy.
-- What each caller receives is unchanged: the payloads are built by the same queries as before
-- (atlas_data_live = the old atlas_data body, atlas_preview_live = the old atlas_preview body), and the cache is only
-- reachable through atlas_data() (signed-in) and atlas_preview() (anyone), with the same grants as before.
-- atlas_data() becomes SECURITY DEFINER so it can read the cache; it already ran as the owner whenever atlas_preview()
-- called it, and the dry run proves the definer build equals the old signed-in result byte for byte.
-- NOTE: as a definer, atlas_data() ignores row-level security. That is right today (every signed-in account reads the
-- same rows; directory_events filters archived itself); any future per-user rule must be added to atlas_data_live().
--
-- LOW: geo_norm() no longer executable by anon / PUBLIC and pinned to pg_catalog; atlas_unplaced_cities() is
-- service-role only (it is an admin tool; the website never calls it); every Atlas function's search_path lists
-- pg_temp last explicitly.
-- Undo: 20261224000001_atlas_hardening_rollback.sql.

-- ------------------------------------------------------------------ the shared copy (no client role can read it)
CREATE TABLE IF NOT EXISTS public.atlas_cache (
  key      text PRIMARY KEY CHECK (key IN ('data', 'preview')),
  payload  jsonb NOT NULL,
  built_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE public.atlas_cache ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.atlas_cache FROM PUBLIC, anon, authenticated;

-- ------------------------------------------------------------------ the live builders (the old bodies, unchanged)
CREATE OR REPLACE FUNCTION public.atlas_data_live()
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path = public, pg_temp AS $$
  WITH ev AS (
    SELECT d.* FROM directory_events d
    WHERE d.start_date IS NULL OR d.start_date >= current_date OR d.end_date >= current_date
  ),
  sess AS (
    SELECT s.id, s.course_id, s.start_date, s.end_date, btrim(s.city) AS city, s.region, s.country
    FROM course_sessions s JOIN ev ON ev.id = s.course_id
    WHERE s.start_date >= current_date AND NULLIF(btrim(s.city), '') IS NOT NULL
  ),
  places AS (
    SELECT DISTINCT btrim(city) AS city, country, region FROM ev WHERE NULLIF(btrim(city), '') IS NOT NULL
    UNION
    SELECT DISTINCT city, country, region FROM sess
  ),
  pos AS (
    SELECT p.city, p.country, p.region, r.lat, r.lon
    FROM places p LEFT JOIN LATERAL geo_resolve(p.city, p.country, p.region) r ON true
  )
  SELECT jsonb_build_object(
    'generated', current_date,
    'events', COALESCE((SELECT jsonb_agg(jsonb_build_object(
        'id', ev.id, 'name', ev.conference_name, 'specialty', ev.specialty, 'type', ev.event_type,
        'start', ev.start_date, 'end', ev.end_date, 'format', ev.event_format,
        'city', NULLIF(btrim(ev.city), ''), 'region', ev.region, 'country', ev.country,
        'lat', pos.lat, 'lon', pos.lon,
        'society', ev.society, 'sourceShortName', ev.source_short_name,
        'cpd', ev.cpd_accredited, 'cpdPoints', ev.cpd_points,
        'abstractOpen', ev.abstract_open, 'abstractDeadline', ev.abstract_deadline,
        'abstractNote', ev.abstract_deadline_note,
        'priceBand', ev.price_band, 'priceFrom', ev.price_from, 'priceCurrency', ev.price_currency,
        'nextEarlyBird', ev.next_early_bird_deadline,
        'nonClinical', ev.is_non_clinical, 'flagship', ev.is_flagship, 'onDemand', ev.is_on_demand,
        'scheduleType', ev.schedule_type, 'locationCount', ev.location_count,
        'mayBeCancelled', ev.may_be_cancelled, 'organiserUrl', ev.organiser_url)
      ORDER BY ev.start_date NULLS LAST, ev.id)
      FROM ev LEFT JOIN pos ON pos.city = btrim(ev.city) AND pos.country IS NOT DISTINCT FROM ev.country
        AND pos.region IS NOT DISTINCT FROM ev.region), '[]'::jsonb),
    'sessions', COALESCE((SELECT jsonb_agg(jsonb_build_object(
        'id', sess.id, 'courseId', sess.course_id, 'start', sess.start_date, 'end', sess.end_date,
        'city', sess.city, 'region', sess.region, 'country', sess.country, 'lat', pos.lat, 'lon', pos.lon)
      ORDER BY sess.start_date, sess.id)
      FROM sess LEFT JOIN pos ON pos.city = sess.city AND pos.country IS NOT DISTINCT FROM sess.country
        AND pos.region IS NOT DISTINCT FROM sess.region), '[]'::jsonb)
  )
$$;
REVOKE ALL ON FUNCTION public.atlas_data_live() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_data_live() TO service_role;

CREATE OR REPLACE FUNCTION public.atlas_preview_live(j jsonb)
RETURNS jsonb LANGUAGE sql IMMUTABLE SECURITY INVOKER SET search_path = public, pg_temp AS $$
  WITH raw AS (SELECT j),
  ev AS (
    SELECT (e->>'id')::bigint AS id, e->>'format' AS format, NULLIF(btrim(e->>'city'), '') AS city,
           NULLIF(btrim(e->>'country'), '') AS country, (e->>'lat')::float8 AS lat, (e->>'lon')::float8 AS lon
    FROM raw, jsonb_array_elements(raw.j->'events') e
    WHERE NOT COALESCE((e->>'nonClinical')::boolean, false)
  ),
  ss AS (
    SELECT (s->>'courseId')::bigint AS course_id, NULLIF(btrim(s->>'city'), '') AS city,
           NULLIF(btrim(s->>'country'), '') AS country, (s->>'lat')::float8 AS lat, (s->>'lon')::float8 AS lon
    FROM raw, jsonb_array_elements(raw.j->'sessions') s
    WHERE s->>'lat' IS NOT NULL AND s->>'lon' IS NOT NULL AND NULLIF(btrim(s->>'city'), '') IS NOT NULL
  ),
  inperson AS (SELECT * FROM ev WHERE COALESCE(format, '') <> 'online'),
  pins AS (
    SELECT DISTINCT i.id, ss.city, ss.country, round(ss.lat::numeric, 2) AS la, round(ss.lon::numeric, 2) AS lo
    FROM inperson i JOIN ss ON ss.course_id = i.id
    UNION ALL
    SELECT i.id, i.city, i.country, round(i.lat::numeric, 2), round(i.lon::numeric, 2)
    FROM inperson i
    WHERE NOT EXISTS (SELECT 1 FROM ss WHERE ss.course_id = i.id)
      AND i.city IS NOT NULL AND i.lat IS NOT NULL AND i.lon IS NOT NULL
  ),
  grouped AS (
    SELECT min(city) AS city, min(country) AS country, la, lo, count(DISTINCT id) AS n
    FROM pins GROUP BY lower(city), lower(COALESCE(country, '')), la, lo
  )
  SELECT jsonb_build_object(
    'generated', j->'generated',
    'places', COALESCE((SELECT jsonb_agg(jsonb_build_object('city', city, 'country', country, 'lat', la, 'lon', lo, 'n', n)
                        ORDER BY n DESC, city) FROM grouped), '[]'::jsonb),
    'placed', (SELECT count(DISTINCT id) FROM pins),
    'online', (SELECT count(*) FROM ev WHERE format = 'online'),
    'unplaced', (SELECT count(*) FROM inperson i WHERE NOT EXISTS (SELECT 1 FROM pins p WHERE p.id = i.id))
  )
$$;
REVOKE ALL ON FUNCTION public.atlas_preview_live(jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_preview_live(jsonb) TO service_role;

-- ------------------------------------------------------------------ the cache reader (internal)
CREATE OR REPLACE FUNCTION public.atlas_cache_get(p_key text)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp AS $$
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
REVOKE ALL ON FUNCTION public.atlas_cache_get(text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_cache_get(text) TO service_role;

-- ------------------------------------------------------------------ the public entry points (same names, same grants)
CREATE OR REPLACE FUNCTION public.atlas_data()
RETURNS jsonb LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT public.atlas_cache_get('data')
$$;
REVOKE ALL ON FUNCTION public.atlas_data() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.atlas_data() TO authenticated, service_role;

CREATE OR REPLACE FUNCTION public.atlas_preview()
RETURNS jsonb LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT public.atlas_cache_get('preview')
$$;
REVOKE ALL ON FUNCTION public.atlas_preview() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.atlas_preview() TO anon, authenticated, service_role;

-- ------------------------------------------------------------------ LOW findings
ALTER FUNCTION public.geo_norm(text) SET search_path = pg_catalog;
REVOKE ALL ON FUNCTION public.geo_norm(text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.geo_norm(text) TO authenticated, service_role;

ALTER FUNCTION public.geo_resolve(text, text, text) SET search_path = public, pg_temp;

ALTER FUNCTION public.atlas_unplaced_cities() SET search_path = public, pg_temp;
REVOKE ALL ON FUNCTION public.atlas_unplaced_cities() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_unplaced_cities() TO service_role;

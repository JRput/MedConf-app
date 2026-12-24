-- Rollback for 20261224000001_atlas_hardening: puts atlas_data() and atlas_preview() back exactly as they were
-- (copied verbatim from 20261223000002_atlas_places.sql and 20261224000000_atlas_preview.sql), restores the old
-- grants and search paths, then drops the cache, its reader and the live builders. Run it as one transaction.
-- ORDER: run 20261224000002_atlas_cache_utc_rollback.sql FIRST (it alters functions this script drops).
BEGIN;

CREATE OR REPLACE FUNCTION public.atlas_data()
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path = public AS $$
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
REVOKE ALL ON FUNCTION public.atlas_data() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.atlas_data() TO authenticated, service_role;

CREATE OR REPLACE FUNCTION public.atlas_preview()
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  WITH raw AS (SELECT public.atlas_data() AS j),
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
    -- courses with placed sessions: one pin per distinct town
    SELECT DISTINCT i.id, ss.city, ss.country, round(ss.lat::numeric, 2) AS la, round(ss.lon::numeric, 2) AS lo
    FROM inperson i JOIN ss ON ss.course_id = i.id
    UNION ALL
    -- everything else: its own city, when placed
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
    'generated', current_date,
    'places', COALESCE((SELECT jsonb_agg(jsonb_build_object('city', city, 'country', country, 'lat', la, 'lon', lo, 'n', n)
                        ORDER BY n DESC, city) FROM grouped), '[]'::jsonb),
    'placed', (SELECT count(DISTINCT id) FROM pins),
    'online', (SELECT count(*) FROM ev WHERE format = 'online'),
    'unplaced', (SELECT count(*) FROM inperson i WHERE NOT EXISTS (SELECT 1 FROM pins p WHERE p.id = i.id))
  )
$$;
REVOKE ALL ON FUNCTION public.atlas_preview() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.atlas_preview() TO anon, authenticated, service_role;

DROP FUNCTION IF EXISTS public.atlas_cache_get(text);
DROP FUNCTION IF EXISTS public.atlas_preview_live(jsonb);
DROP FUNCTION IF EXISTS public.atlas_data_live();
DROP TABLE IF EXISTS public.atlas_cache;

ALTER FUNCTION public.geo_norm(text) RESET search_path;
GRANT EXECUTE ON FUNCTION public.geo_norm(text) TO PUBLIC, anon, authenticated, service_role;
ALTER FUNCTION public.geo_resolve(text, text, text) SET search_path = public;
ALTER FUNCTION public.atlas_unplaced_cities() SET search_path = public;
GRANT EXECUTE ON FUNCTION public.atlas_unplaced_cities() TO authenticated, service_role;

COMMIT;

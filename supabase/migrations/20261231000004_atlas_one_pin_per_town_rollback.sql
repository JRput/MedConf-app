-- Undo of 20261231000004_atlas_one_pin_per_town: the old builder, no Keystone / Madeira position, no name / country columns.

CREATE OR REPLACE FUNCTION public.atlas_data_live()
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path = public, pg_temp SET timezone = 'UTC' AS $$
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

DELETE FROM public.geo_place_overrides WHERE city_key IN ('keystone', 'madeira') AND country = '';
ALTER TABLE public.geo_place_overrides DROP COLUMN IF EXISTS place_name, DROP COLUMN IF EXISTS place_country;

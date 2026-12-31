-- Migration 20261231000004_atlas_one_pin_per_town
--
-- The Atlas drew two pins on one spot for 19 towns (checked 2026-12-31): the same town stored with and without its country
-- ('London', 'United Kingdom' / no country) or under two names ('Newcastle' / 'Newcastle upon Tyne'). Its totals counted
-- those towns twice, and towns without a stored country were missing from the country total.
-- 1. geo_place_overrides gains place_name / place_country: the proper name and country of a hand-set place.
-- 2. atlas_data_live: every spot gets one name and one country (the stored country, else the one of the matched town).
-- 3. Keystone is the Colorado resort, not the town in Florida; Madeira is the Portuguese island, not the town in Ohio.
-- Only what the Atlas is given changes: no event, course or price is changed. The Atlas copies refresh by themselves
-- within about 10 minutes. Undo: 20261231000004_atlas_one_pin_per_town_rollback.sql.

ALTER TABLE public.geo_place_overrides ADD COLUMN IF NOT EXISTS place_name text, ADD COLUMN IF NOT EXISTS place_country text;
UPDATE public.geo_place_overrides o SET place_name = v.name, place_country = v.country
  FROM (VALUES
  (public.geo_norm('Breckenridge'), NULL, 'United States'),
  (public.geo_norm('East Malling'), NULL, 'United Kingdom'),
  (public.geo_norm('Salen'), NULL, 'Sweden'),
  (public.geo_norm('Stonehouse'), NULL, 'United Kingdom'),
  (public.geo_norm('Bahgad'), 'Baghdad', 'Iraq'),
  (public.geo_norm('Gujarat'), 'Vapi', 'India'),
  (public.geo_norm('Larissa'), NULL, 'Greece'),
  (public.geo_norm('CorK City Ireland'), 'Cork', 'Ireland'),
  (public.geo_norm('Limerick Ireland'), 'Limerick', 'Ireland'),
  (public.geo_norm('Portlaosie Co Laois'), 'Portlaoise', 'Ireland'),
  (public.geo_norm('High Wycome'), 'High Wycombe', 'United Kingdom'),
  (public.geo_norm('Lambda Medical'), 'Leeds', 'United Kingdom'),
  (public.geo_norm('Barnham Broom Norfolk'), 'Barnham Broom', 'United Kingdom'),
  (public.geo_norm('Greater London (Chelmsford)'), 'Chelmsford', 'United Kingdom')
  ) AS v(key, name, country)
 WHERE o.city_key = v.key AND o.country IN ('', v.country);
INSERT INTO public.geo_place_overrides (city_key, country, lat, lon, note, place_name, place_country) VALUES
  ('keystone', '', 39.6069, -105.9497, 'Colorado ski resort (Keystone Symposia); stored with region United States', NULL, 'United States'),
  ('madeira', '', 32.66568, -16.92547, 'the Portuguese island (Funchal), not Madeira, Ohio', NULL, 'Portugal')
ON CONFLICT (city_key, country) DO UPDATE SET lat = EXCLUDED.lat, lon = EXCLUDED.lon, note = EXCLUDED.note,
  place_name = EXCLUDED.place_name, place_country = EXCLUDED.place_country;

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
  raw AS (                             -- where each stored place is, and its country when none is stored
    SELECT p.city, p.country, p.region, r.lat, r.lon, o.place_name,
           COALESCE(NULLIF(btrim(p.country), ''), o.place_country, gc.our_name, gc.name) AS pin_country
    FROM places p LEFT JOIN LATERAL geo_resolve(p.city, p.country, p.region) r ON true
    LEFT JOIN LATERAL (SELECT x.place_name, x.place_country FROM geo_place_overrides x
                        WHERE r.how = 'override' AND x.city_key = geo_norm(p.city) AND x.lat = r.lat AND x.lon = r.lon
                          AND x.country IN (COALESCE(p.country, ''), '')
                        ORDER BY x.country DESC LIMIT 1) o ON true
    LEFT JOIN geo_places g ON g.geonameid = r.geonameid
    LEFT JOIN geo_countries gc ON gc.iso2 = g.country_code
  ),
  uses AS (
    SELECT city, country, region, count(*) AS n
    FROM (SELECT btrim(city) AS city, country, region FROM ev WHERE NULLIF(btrim(city), '') IS NOT NULL
          UNION ALL SELECT city, country, region FROM sess) x GROUP BY 1, 2, 3
  ),
  names AS (
    SELECT raw.lat, raw.lon, raw.pin_country, COALESCE(raw.place_name, raw.city) AS name, sum(uses.n) AS n
    FROM raw JOIN uses ON uses.city = raw.city AND uses.country IS NOT DISTINCT FROM raw.country
      AND uses.region IS NOT DISTINCT FROM raw.region
    WHERE raw.lat IS NOT NULL GROUP BY 1, 2, 3, 4
  ),
  best AS (                            -- one name per spot: the one most listings use; a fuller name also counts for its
    SELECT DISTINCT ON (a.lat, a.lon, a.pin_country) a.lat, a.lon, a.pin_country, a.name   -- short form ('Washington DC')
    FROM names a JOIN names z ON z.lat = a.lat AND z.lon = a.lon AND z.pin_country IS NOT DISTINCT FROM a.pin_country
      AND starts_with(lower(a.name), lower(z.name))
    GROUP BY a.lat, a.lon, a.pin_country, a.name
    ORDER BY a.lat, a.lon, a.pin_country, sum(z.n) DESC, a.name
  ),
  pos AS (
    SELECT raw.city, raw.country, raw.region, raw.lat, raw.lon, raw.pin_country, COALESCE(best.name, raw.city) AS pin_city
    FROM raw LEFT JOIN best ON best.lat = raw.lat AND best.lon = raw.lon AND best.pin_country IS NOT DISTINCT FROM raw.pin_country
  )
  SELECT jsonb_build_object(
    'generated', current_date,
    'events', COALESCE((SELECT jsonb_agg(jsonb_build_object(
        'id', ev.id, 'name', ev.conference_name, 'specialty', ev.specialty, 'type', ev.event_type,
        'start', ev.start_date, 'end', ev.end_date, 'format', ev.event_format,
        'city', COALESCE(pos.pin_city, NULLIF(btrim(ev.city), '')), 'region', ev.region, 'country', COALESCE(pos.pin_country, ev.country),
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
        'city', COALESCE(pos.pin_city, sess.city), 'region', sess.region, 'country', COALESCE(pos.pin_country, sess.country), 'lat', pos.lat, 'lon', pos.lon)
      ORDER BY sess.start_date, sess.id)
      FROM sess LEFT JOIN pos ON pos.city = sess.city AND pos.country IS NOT DISTINCT FROM sess.country
        AND pos.region IS NOT DISTINCT FROM sess.region), '[]'::jsonb)
  )
$$;
REVOKE ALL ON FUNCTION public.atlas_data_live() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.atlas_data_live() TO service_role;

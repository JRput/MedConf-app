-- Migration 20261223000002_atlas_places  (Atlas, ticket A1)
--
-- Map positions for events, resolved from their city + country against the GeoNames town list (cities1000, CC BY 4.0,
-- credit "GeoNames, https://www.geonames.org/"). The scraper is untouched: a new city the scraper adds tomorrow is
-- positioned by the lookup automatically; a city that cannot be matched gets NO position (never 0,0) and is listed by
-- atlas_unplaced_cities() for an admin to add to geo_place_overrides.
--
-- Tables (RLS on; signed-in users may read the public place facts, nobody may write through the API):
--   geo_places          one row per GeoNames town (name, ascii name, Latin alternate names, country, lat/lon, population)
--   geo_countries       ISO code -> GeoNames country name -> the country name our data uses
--   geo_admin1          US state name -> GeoNames admin1 code (from location_vocab.json us_states)
--   geo_place_overrides hand-made positions that win over GeoNames (key = geo_norm(city) + our country name)
-- Functions:
--   geo_norm(text)                 the ONE normaliser (lower case, common accents folded, punctuation -> space, squeezed)
--   geo_resolve(city, country, region) best match: override > same-country town (US: same state first; exact name
--                                  before alternate name, then biggest population; a missing country is taken from
--                                  the region when it names a US state, a UK region/nation or a country) > no country given: the biggest town only when it dominates
--                                  (5x the next) — an ambiguous name gets no pin
--   atlas_data()                   signed-in only (SECURITY INVOKER over directory_events + course_sessions, whose
--                                  grants already exclude anon): every upcoming or running event with its map position,
--                                  plus each upcoming course session with its own position; one jsonb payload
--   atlas_unplaced_cities()        signed-in only: cities with upcoming events and no position (for review)
-- Undo: 20261223000002_atlas_places_rollback.sql.

-- ------------------------------------------------------------------ normaliser
CREATE OR REPLACE FUNCTION public.geo_norm(t text)
RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT btrim(regexp_replace(
           regexp_replace(
             translate(lower(coalesce(t, '')),
               'àáâãäåāăąçćĉċčďđèéêëēĕėęěĝğġģĥħìíîïĩīĭįıĵķĺļľŀłñńņňŉòóôõöøōŏőŕŗřśŝşšţťŧùúûüũūŭůűųŵýÿŷźżžß',
               'aaaaaaaaacccccddeeeeeeeeegggghhiiiiiiiiijklllllnnnnnooooooooorrrsssstttuuuuuuuuuuwyyyzzzs'),
             '[^a-z0-9]+', ' ', 'g'),
           '\s+', ' ', 'g'))
$$;

-- ------------------------------------------------------------------ tables
CREATE TABLE IF NOT EXISTS public.geo_places (
  geonameid    integer PRIMARY KEY,
  name         text NOT NULL,
  ascii        text NOT NULL,
  country_code char(2) NOT NULL,
  admin1       text,
  lat          double precision NOT NULL,
  lon          double precision NOT NULL,
  population   integer NOT NULL DEFAULT 0,
  feature_code text,
  keys         text[] NOT NULL DEFAULT '{}'   -- geo_norm of name, ascii and Latin alternate names
);
CREATE INDEX IF NOT EXISTS geo_places_keys_gin ON public.geo_places USING gin (keys);
CREATE INDEX IF NOT EXISTS geo_places_country ON public.geo_places (country_code);

CREATE TABLE IF NOT EXISTS public.geo_countries (
  iso2     char(2) PRIMARY KEY,
  name     text NOT NULL,          -- GeoNames' name
  our_name text                    -- the name our conferences.country uses (location_vocab.json), when it differs or matches
);
CREATE UNIQUE INDEX IF NOT EXISTS geo_countries_our_name ON public.geo_countries (our_name) WHERE our_name IS NOT NULL;

CREATE TABLE IF NOT EXISTS public.geo_place_overrides (
  city_key text NOT NULL,          -- geo_norm(city)
  country  text NOT NULL DEFAULT '',-- our country name ('' = any)
  lat      double precision NOT NULL,
  lon      double precision NOT NULL,
  note     text,
  PRIMARY KEY (city_key, country)
);

CREATE TABLE IF NOT EXISTS public.geo_admin1 (
  country_iso char(2) NOT NULL,
  name        text NOT NULL,     -- our region name (US state, e.g. 'Pennsylvania')
  code        text NOT NULL,     -- GeoNames admin1 code (US: the postal code, e.g. 'PA')
  PRIMARY KEY (country_iso, name)
);

ALTER TABLE public.geo_admin1          ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS geo_admin1_read ON public.geo_admin1;
CREATE POLICY geo_admin1_read ON public.geo_admin1 FOR SELECT TO authenticated USING (true);
REVOKE ALL ON public.geo_admin1 FROM anon;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON public.geo_admin1 FROM authenticated;
GRANT SELECT ON public.geo_admin1 TO authenticated;

ALTER TABLE public.geo_places          ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.geo_countries       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.geo_place_overrides ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS geo_places_read ON public.geo_places;
DROP POLICY IF EXISTS geo_countries_read ON public.geo_countries;
DROP POLICY IF EXISTS geo_place_overrides_read ON public.geo_place_overrides;
CREATE POLICY geo_places_read          ON public.geo_places          FOR SELECT TO authenticated USING (true);
CREATE POLICY geo_countries_read       ON public.geo_countries       FOR SELECT TO authenticated USING (true);
CREATE POLICY geo_place_overrides_read ON public.geo_place_overrides FOR SELECT TO authenticated USING (true);
REVOKE ALL ON public.geo_places, public.geo_countries, public.geo_place_overrides FROM anon;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON public.geo_places, public.geo_countries, public.geo_place_overrides FROM authenticated;
GRANT SELECT ON public.geo_places, public.geo_countries, public.geo_place_overrides TO authenticated;

-- ------------------------------------------------------------------ resolver
CREATE OR REPLACE FUNCTION public.geo_resolve(p_city text, p_country text, p_region text DEFAULT NULL)
RETURNS TABLE (lat double precision, lon double precision, geonameid integer, how text)
LANGUAGE plpgsql STABLE SET search_path = public AS $$
DECLARE
  k text := geo_norm(p_city);
  ctry text := NULLIF(btrim(coalesce(p_country, '')), '');
  iso char(2);
  st text;
  r record;
  r2 record;
BEGIN
  IF k = '' THEN RETURN; END IF;
  SELECT o.lat, o.lon INTO r FROM geo_place_overrides o
   WHERE o.city_key = k AND o.country IN (coalesce(ctry, ''), '')
   ORDER BY (o.country = coalesce(ctry, '')) DESC LIMIT 1;
  IF FOUND THEN lat := r.lat; lon := r.lon; geonameid := NULL; how := 'override'; RETURN NEXT; RETURN; END IF;

  -- The region can carry what the country lacks: a US state ('Colorado'), a UK region/nation ('England'), or the
  -- country itself ('United States').
  IF ctry IS NULL AND p_region IS NOT NULL THEN
    SELECT CASE WHEN a.country_iso = 'US' THEN 'United States' END INTO ctry FROM geo_admin1 a WHERE a.name = p_region LIMIT 1;
    IF ctry IS NULL AND p_region IN ('England', 'Scotland', 'Wales', 'Northern Ireland', 'London', 'South East', 'South West',
        'East of England', 'East Midlands', 'West Midlands', 'Yorkshire and the Humber', 'North East', 'North West') THEN
      ctry := 'United Kingdom';
    END IF;
    IF ctry IS NULL THEN SELECT c.our_name INTO ctry FROM geo_countries c WHERE c.our_name = p_region LIMIT 1; END IF;
  END IF;

  IF ctry IS NOT NULL THEN
    SELECT c.iso2 INTO iso FROM geo_countries c WHERE c.our_name = ctry OR c.name = ctry
     ORDER BY (c.our_name = ctry) DESC LIMIT 1;
    IF iso IS NULL THEN RETURN; END IF;
    SELECT a.code INTO st FROM geo_admin1 a WHERE a.country_iso = iso AND a.name = p_region;
    SELECT g.lat, g.lon, g.geonameid INTO r FROM geo_places g
     WHERE g.keys @> ARRAY[k] AND g.country_code = iso
     ORDER BY (st IS NOT NULL AND g.admin1 = st) DESC, (geo_norm(g.name) = k OR geo_norm(g.ascii) = k) DESC,
              g.population DESC, g.geonameid
     LIMIT 1;
    IF FOUND THEN lat := r.lat; lon := r.lon; geonameid := r.geonameid; how := 'country'; RETURN NEXT; END IF;
    RETURN;
  END IF;

  -- Nothing to go on but the name: only a dominant match (exact names, 5x the next biggest town).
  SELECT g.lat, g.lon, g.geonameid, g.population INTO r FROM geo_places g
   WHERE g.keys @> ARRAY[k] AND (geo_norm(g.name) = k OR geo_norm(g.ascii) = k)
   ORDER BY g.population DESC, g.geonameid LIMIT 1;
  IF NOT FOUND THEN RETURN; END IF;
  SELECT g.population INTO r2 FROM geo_places g
   WHERE g.keys @> ARRAY[k] AND (geo_norm(g.name) = k OR geo_norm(g.ascii) = k) AND g.geonameid <> r.geonameid
   ORDER BY g.population DESC LIMIT 1;
  IF FOUND AND r.population < 5 * greatest(r2.population, 1) THEN RETURN; END IF;
  lat := r.lat; lon := r.lon; geonameid := r.geonameid; how := 'global'; RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION public.geo_resolve(text, text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.geo_resolve(text, text, text) TO authenticated, service_role;

-- Hand-set positions (town centres; places too small for the 1,000-person list, or names that are venues):
INSERT INTO public.geo_place_overrides (city_key, country, lat, lon, note) VALUES
  ('lake buena vista', 'United States', 28.3772, -81.5197, 'Florida; under 1,000 residents'),
  ('boyne falls', 'United States', 45.1683, -84.9156, 'Michigan; under 1,000 residents'),
  ('breckenridge', '', 39.4817, -106.0384, 'Colorado ski resort (medical meetings); stored with region United States'),
  ('bali', 'Indonesia', -8.4095, 115.1889, 'island, not a town'),
  ('hong kong sar', 'Hong Kong', 22.3193, 114.1694, 'name variant'),
  ('rodney bay', 'Saint Lucia', 14.0767, -60.9533, 'resort area'),
  ('messe erfurt', 'Germany', 50.9800, 10.9690, 'venue name stored as city -> Erfurt fairground'),
  ('east malling', '', 51.2878, 0.4396, 'Kent, UK; stored without country')
ON CONFLICT (city_key, country) DO UPDATE SET lat = EXCLUDED.lat, lon = EXCLUDED.lon, note = EXCLUDED.note;

-- ------------------------------------------------------------------ the Atlas payload (signed-in only)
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

CREATE OR REPLACE FUNCTION public.atlas_unplaced_cities()
RETURNS TABLE (city text, country text, events bigint) LANGUAGE sql STABLE SECURITY INVOKER SET search_path = public AS $$
  WITH ev AS (
    SELECT btrim(d.city) AS city, d.country, d.region FROM directory_events d
    WHERE (d.start_date IS NULL OR d.start_date >= current_date OR d.end_date >= current_date)
      AND NULLIF(btrim(d.city), '') IS NOT NULL AND COALESCE(d.event_format, '') <> 'online'
  )
  , grp AS (SELECT ev.city, ev.country, ev.region, count(*) AS n FROM ev GROUP BY ev.city, ev.country, ev.region)
  SELECT grp.city, grp.country, grp.n FROM grp
  WHERE NOT EXISTS (SELECT 1 FROM geo_resolve(grp.city, grp.country, grp.region))
  ORDER BY grp.n DESC, grp.city
$$;
REVOKE ALL ON FUNCTION public.atlas_unplaced_cities() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.atlas_unplaced_cities() TO authenticated, service_role;

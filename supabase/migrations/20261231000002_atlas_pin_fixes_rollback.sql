-- Undo of 20261231000002_atlas_pin_fixes: the function, the hand-set positions, the UK regions and Cottingham's
-- population go back to what they were.

CREATE OR REPLACE FUNCTION public.geo_resolve(p_city text, p_country text, p_region text DEFAULT NULL)
RETURNS TABLE (lat double precision, lon double precision, geonameid integer, how text)
LANGUAGE plpgsql STABLE SET search_path = public, pg_temp AS $$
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

DELETE FROM public.geo_place_overrides
 WHERE (city_key, country) IN (('newcastle', 'United Kingdom'), ('glendale', 'United States'),
                               ('poertschach', 'Austria'), ('lost pines', 'United States'));
DELETE FROM public.geo_admin1 WHERE country_iso = 'GB';
UPDATE public.geo_places SET population = 0 WHERE geonameid = 2652262 AND population = 17164;

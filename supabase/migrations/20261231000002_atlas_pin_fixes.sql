-- Migration 20261231000002_atlas_pin_fixes
--
-- The Atlas put nine listings in the wrong town and left two events without a pin (checked 2026-12-31):
--   Newcastle (3 events, 2 courses) and Bangor, Wales (2 courses) sat in Northern Ireland; Cottingham near Hull sat in
--   Northamptonshire; Glendale, California sat in Arizona; Poertschach (Austria) and Lost Pines (Texas) had no pin.
-- 1. geo_admin1 gains the UK regions, so a stored region picks the right nation, as US states already do.
-- 2. geo_resolve: a hand-set position gives way when the stored region names a state or nation with its own town of
--    that name. Nothing else in the function changes.
-- 3. Four hand-set positions, and the missing population of Cottingham, East Riding (17,164, 2011 census; GeoNames says 0).
-- No event, course or price is changed. The Atlas copies refresh by themselves within about 10 minutes.
-- Undo: 20261231000002_atlas_pin_fixes_rollback.sql.

INSERT INTO public.geo_admin1 (country_iso, name, code) VALUES
  ('GB', 'England', 'ENG'),
  ('GB', 'London', 'ENG'),
  ('GB', 'South East', 'ENG'),
  ('GB', 'South West', 'ENG'),
  ('GB', 'East of England', 'ENG'),
  ('GB', 'East Midlands', 'ENG'),
  ('GB', 'West Midlands', 'ENG'),
  ('GB', 'Yorkshire and the Humber', 'ENG'),
  ('GB', 'North East', 'ENG'),
  ('GB', 'North West', 'ENG'),
  ('GB', 'Scotland', 'SCT'),
  ('GB', 'Wales', 'WLS'),
  ('GB', 'Northern Ireland', 'NIR')
ON CONFLICT (country_iso, name) DO UPDATE SET code = EXCLUDED.code;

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
  -- A hand-set position wins, unless the region names a state / UK nation that has its own town of that name
  -- ('Glendale' + Arizona, 'Newcastle' + Northern Ireland): then the normal lookup below finds that town.
  SELECT o.lat, o.lon INTO r FROM geo_place_overrides o
   WHERE o.city_key = k AND o.country IN (coalesce(ctry, ''), '')
     AND NOT EXISTS (SELECT 1 FROM geo_admin1 a JOIN geo_places g ON g.country_code = a.country_iso AND g.admin1 = a.code
                      WHERE a.name = p_region AND g.keys @> ARRAY[k])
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

INSERT INTO public.geo_place_overrides (city_key, country, lat, lon, note) VALUES
  ('newcastle', 'United Kingdom', 54.97328, -1.61396, 'Newcastle upon Tyne; the exact name alone is a small town in Northern Ireland'),
  ('glendale', 'United States', 34.14251, -118.25508, 'California; used only when no state is stored (USC Verdugo Hills Hospital event)'),
  ('poertschach', 'Austria', 46.63639, 14.14639, 'Portschach am Worthersee; GeoNames lists the short name without the e'),
  ('lost pines', 'United States', 30.1399, -97.4661, 'Texas; resort near Bastrop (Hyatt Lost Pines)')
ON CONFLICT (city_key, country) DO UPDATE SET lat = EXCLUDED.lat, lon = EXCLUDED.lon, note = EXCLUDED.note;

UPDATE public.geo_places SET population = 17164 WHERE geonameid = 2652262 AND population = 0;

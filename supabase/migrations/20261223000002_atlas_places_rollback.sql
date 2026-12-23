-- Rollback for 20261223000002_atlas_places: removes the Atlas place tables and functions. Nothing else depends on them
-- outside the website's /atlas page.
DROP FUNCTION IF EXISTS public.atlas_unplaced_cities();
DROP FUNCTION IF EXISTS public.atlas_data();
DROP FUNCTION IF EXISTS public.geo_resolve(text, text, text);
DROP TABLE IF EXISTS public.geo_admin1;
DROP TABLE IF EXISTS public.geo_place_overrides;
DROP TABLE IF EXISTS public.geo_countries;
DROP TABLE IF EXISTS public.geo_places;
DROP FUNCTION IF EXISTS public.geo_norm(text);

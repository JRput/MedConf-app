-- Migration 20261223000003_atlas_geo_grants (review R-ATLAS LOW 4): the geo tables keep ONLY SELECT for signed-in users.
-- Supabase's default grants had also given authenticated REFERENCES / TRIGGER / MAINTAIN (not reachable through the API,
-- removed for tidiness). anon keeps nothing. Rollback: not needed (re-granting defaults would only widen access).
REVOKE ALL ON public.geo_places, public.geo_countries, public.geo_place_overrides, public.geo_admin1 FROM anon, authenticated;
GRANT SELECT ON public.geo_places, public.geo_countries, public.geo_place_overrides, public.geo_admin1 TO authenticated;

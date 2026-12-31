-- Migration 20261231000003_atlas_unmatched_places
--
-- Hand-set positions for 16 place names the Atlas could not match (checked 2026-12-31): misspelt towns, areas that are
-- not towns, villages missing from GeoNames, and names stored without a country. Pins only: no event, course or price
-- changes. The Atlas copies refresh by themselves within about 10 minutes.
-- Undo: 20261231000003_atlas_unmatched_places_rollback.sql.

INSERT INTO public.geo_place_overrides (city_key, country, lat, lon, note) VALUES
  (public.geo_norm('Salen'), '', 61.15572, 13.26941, 'Salen, Sweden (ski resort); stored without country'),
  (public.geo_norm('Stonehouse'), '', 51.75, -2.28333, 'Gloucestershire; stored without country (Woodchester Park event)'),
  (public.geo_norm('Bahgad'), '', 33.34058, 44.40088, 'Baghdad, misspelt on the organiser''s list'),
  (public.geo_norm('Gujarat'), '', 20.37175, 72.90493, 'Vapi: Meril Academy, Muktanand Marg; the state is stored as the town'),
  (public.geo_norm('Larissa'), '', 39.62847, 22.42112, 'Larisa, Greece'),
  (public.geo_norm('CorK City Ireland'), '', 51.89797, -8.47061, 'Cork'),
  (public.geo_norm('Limerick Ireland'), '', 52.66472, -8.62306, 'Limerick'),
  (public.geo_norm('Portlaosie Co Laois'), '', 53.03441, -7.29979, 'Portlaoise, misspelt on the organiser''s list'),
  (public.geo_norm('High Wycome'), '', 51.62907, -0.74934, 'High Wycombe, misspelt on the organiser''s list'),
  (public.geo_norm('Lambda Medical'), '', 53.79648, -1.54785, 'training company stored as the town; its other dates on the same list are in Leeds'),
  (public.geo_norm('Barnham Broom Norfolk'), 'United Kingdom', 52.62465, 1.07505, 'Barnham Broom village'),
  (public.geo_norm('Cosford'), 'United Kingdom', 52.64381, -2.30232, 'Midlands Air Ambulance base'),
  (public.geo_norm('Gatwick'), 'United Kingdom', 51.15408, -0.18232, 'Gatwick Airport'),
  (public.geo_norm('Greater London (Chelmsford)'), 'United Kingdom', 51.73575, 0.46958, 'Chelmsford'),
  (public.geo_norm('West London'), 'United Kingdom', 51.5131, -0.3044, 'area, not a town (Ealing used as its centre); the organiser gives no venue'),
  (public.geo_norm('Wirral'), 'United Kingdom', 53.36988, -3.09568, 'borough, not a town; Arrowe Park Hospital')
ON CONFLICT (city_key, country) DO UPDATE SET lat = EXCLUDED.lat, lon = EXCLUDED.lon, note = EXCLUDED.note;

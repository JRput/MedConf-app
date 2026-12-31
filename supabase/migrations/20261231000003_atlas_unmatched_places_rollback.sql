-- Undo of 20261231000003_atlas_unmatched_places: removes the 16 hand-set positions.

DELETE FROM public.geo_place_overrides WHERE (city_key, country) IN (
  (public.geo_norm('Salen'), ''),
  (public.geo_norm('Stonehouse'), ''),
  (public.geo_norm('Bahgad'), ''),
  (public.geo_norm('Gujarat'), ''),
  (public.geo_norm('Larissa'), ''),
  (public.geo_norm('CorK City Ireland'), ''),
  (public.geo_norm('Limerick Ireland'), ''),
  (public.geo_norm('Portlaosie Co Laois'), ''),
  (public.geo_norm('High Wycome'), ''),
  (public.geo_norm('Lambda Medical'), ''),
  (public.geo_norm('Barnham Broom Norfolk'), 'United Kingdom'),
  (public.geo_norm('Cosford'), 'United Kingdom'),
  (public.geo_norm('Gatwick'), 'United Kingdom'),
  (public.geo_norm('Greater London (Chelmsford)'), 'United Kingdom'),
  (public.geo_norm('West London'), 'United Kingdom'),
  (public.geo_norm('Wirral'), 'United Kingdom'));

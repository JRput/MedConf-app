-- Migration 20261224000000_atlas_preview — the public Atlas teaser (ATLAS_PLAN.md §9 decision 2, owner: "recommended").
--
-- atlas_preview() is the ONLY Atlas data a signed-out visitor can reach. It returns, for the directory's default view
-- (upcoming or still running, non-clinical hidden), one row per pinned place: city, country, rounded position and the
-- number of events there, plus three totals. Nothing else: no event names, ids, dates, fees, CPD, abstract status,
-- venues or links (the anonymous guarantee). Same bounded, aggregate shape as home_preview().cities.
--
-- Counting rules mirror the signed-in Atlas exactly (medconf-website/src/lib/atlas/filters.ts selectAtlas with the
-- default state, and data.ts compactAtlas place keys):
--   * online events are counted in `online`, never pinned;
--   * a course with any upcoming session in a placed town is pinned at each such town (once per town);
--   * otherwise an event is pinned at its own city when that city has a position;
--   * an event with neither is counted in `unplaced`;
--   * places are grouped by lower(city) + lower(country) + position rounded to 2 decimals.
-- SECURITY DEFINER because anon has no read on directory_events / course_sessions / geo tables; it calls the existing
-- atlas_data() (SECURITY INVOKER, so it runs with this function owner's rights) and aggregates it, so the two can
-- never drift apart. Rollback: 20261224000000_atlas_preview_rollback.sql.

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

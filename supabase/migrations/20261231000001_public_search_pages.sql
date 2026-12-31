-- Public search pages (owner, 30 Dec 2026). Every function keeps its name, arguments and result type, so the live
-- website works before and after: it copies only the keys it knows and lists at most 10 rows until its next release.
--
-- 1. landing_shown(total): how many events a public list shows. One fifth of them, at least 10 and at most 20.
--    Same rule in medconf-website/src/lib/landing-copy.ts (landingShown); a list with fewer than 10 shows them all.
-- 2. landing_events: that many rows instead of 10. Same columns, same row rules, same grants.
-- 3. event_preview: + country, has_venue (yes or no, never the venue), abstract_deadline, abstract_opens,
--    abstract_opens_text. How to submit, the note and every link stay out.
-- 4. public_abstract_deadlines(): NEW. The next open calls for abstracts, soonest first, and how many there are.
-- 5. home_preview: landing_societies was cut at 200 societies (266 have events today); now 500. Nothing else changes.
-- 6. sitemap_events: leaves out the pages that ask search engines to skip them.
--
-- Rollback: 20261231000001_public_search_pages_rollback.sql. No BEGIN/COMMIT (the applier wraps).
SET LOCAL lock_timeout = '10s';

CREATE OR REPLACE FUNCTION public.landing_shown(p_total bigint)
RETURNS integer LANGUAGE sql IMMUTABLE SET search_path = pg_catalog AS $$
  SELECT GREATEST(10, LEAST(20, round(COALESCE(p_total, 0) / 5.0)))::integer
$$;
REVOKE ALL ON FUNCTION public.landing_shown(bigint) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.landing_shown(bigint) TO service_role;

-- "Submission opens 1 January 2027; ..." -> 2027-01-01. Anything else -> NULL, never an error.
CREATE OR REPLACE FUNCTION public.abstract_opens_in_note(p_note text)
RETURNS date LANGUAGE plpgsql IMMUTABLE SET search_path = pg_catalog AS $$
DECLARE
  m text[] := regexp_match(p_note, '^(?:abstract )?submissions? opens? (\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December) (20\d{2})\M', 'i');
BEGIN
  IF m IS NULL THEN RETURN NULL; END IF;
  RETURN make_date(m[3]::int, extract(month FROM to_date(m[2], 'Month'))::int, m[1]::int);
EXCEPTION WHEN others THEN
  RETURN NULL;
END $$;
REVOKE ALL ON FUNCTION public.abstract_opens_in_note(text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.abstract_opens_in_note(text) TO service_role;

CREATE OR REPLACE FUNCTION public.landing_events(p_kind text, p_key text, p_specialty_raw text[] DEFAULT NULL)
RETURNS TABLE (
  id               integer,
  conference_name  text,
  start_date       date,
  end_date         date,
  city             text,
  country          text,
  event_format     text,
  event_type       text,
  society          text,
  schedule_type    text,
  location_count   integer,
  location_sample  text[],
  may_be_cancelled boolean,
  total_count      integer
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
#variable_conflict use_column
DECLARE
  v_leader  boolean := FALSE;
BEGIN
  -- Input validation: anything unexpected is zero rows, never an error.
  IF p_kind IS NULL OR p_kind NOT IN ('specialty', 'society') THEN
    RETURN;
  END IF;
  IF p_key IS NULL OR length(p_key) < 1 OR length(p_key) > 100 THEN
    RETURN;
  END IF;

  IF p_kind = 'society' THEN
    RETURN QUERY
    SELECT x.id, x.conference_name, x.start_date, x.end_date, x.city, x.country, x.event_format, x.event_type,
           x.society, x.schedule_type, x.location_count, x.location_sample, x.may_be_cancelled, x.total_count
      FROM (
      SELECT c.id, c.conference_name, c.start_date, c.end_date, c.city, c.country,
             c.event_format, c.event_type, s.society,
             c.schedule_type, c.location_count,
             CASE WHEN c.schedule_type = 'sessions' THEN c.location_sample END AS location_sample,
             (c.cancel_notice IS NOT NULL) AS may_be_cancelled,
             (count(*) OVER ())::integer AS total_count,
             row_number() OVER (ORDER BY c.start_date ASC, c.id ASC) AS rn
        FROM public.conferences c
        JOIN public.scraper_sources s ON s.id = c.source_id
       WHERE s.society = p_key
         AND c.archived = FALSE
         AND c.is_non_clinical = FALSE
         AND public.landing_window(c.start_date, c.end_date, c.is_on_demand)
      ) x
     WHERE x.rn <= public.landing_shown(x.total_count)
     ORDER BY x.rn;
    RETURN;
  END IF;

  -- p_kind = 'specialty'
  IF p_key !~ '^[a-z][a-z0-9-]{0,63}$' THEN
    RETURN;
  END IF;
  IF p_specialty_raw IS NULL OR cardinality(p_specialty_raw) < 1 OR cardinality(p_specialty_raw) > 400 THEN
    RETURN;
  END IF;
  IF EXISTS (SELECT 1 FROM unnest(p_specialty_raw) AS r(v) WHERE r.v IS NULL OR length(r.v) < 1 OR length(r.v) > 200) THEN
    RETURN;
  END IF;
  v_leader := (p_key = 'leadership-management');

  RETURN QUERY
  SELECT x.id, x.conference_name, x.start_date, x.end_date, x.city, x.country, x.event_format, x.event_type,
         x.society, x.schedule_type, x.location_count, x.location_sample, x.may_be_cancelled, x.total_count
    FROM (
    SELECT c.id, c.conference_name, c.start_date, c.end_date, c.city, c.country,
           c.event_format, c.event_type, s.society,
           c.schedule_type, c.location_count,
           CASE WHEN c.schedule_type = 'sessions' THEN c.location_sample END AS location_sample,
           (c.cancel_notice IS NOT NULL) AS may_be_cancelled,
           (count(*) OVER ())::integer AS total_count,
           row_number() OVER (ORDER BY c.start_date ASC, c.id ASC) AS rn
      FROM public.conferences c
      LEFT JOIN public.scraper_sources s ON s.id = c.source_id
     WHERE c.specialty = ANY (p_specialty_raw)
       AND c.archived = FALSE
       AND (v_leader OR c.is_non_clinical = FALSE)
       AND public.landing_window(c.start_date, c.end_date, c.is_on_demand)
    ) x
   WHERE x.rn <= public.landing_shown(x.total_count)
   ORDER BY x.rn;
END $$;

REVOKE ALL ON FUNCTION public.landing_events(text, text, text[]) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.landing_events(text, text, text[]) TO anon, authenticated, service_role;

COMMENT ON FUNCTION public.landing_events(text, text, text[]) IS
  'UX Brief E §5 + ticket R-T4: public specialty/society landing pages. 13 public columns only (names, dates, places, society, format, type, location count/sample, may-be-cancelled flag; no fees, CPD, deadlines) plus total_count; one fifth of the rows, at least 10 and at most 20 (landing_shown), next 12 months (landing_window), clinical only except the leadership-management parent. Migrations 20261213000008, 20261214000020, 20261231000001.';


CREATE OR REPLACE FUNCTION public.event_preview(p_id integer)
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT jsonb_build_object(
    'id', c.id,
    'conference_name', c.conference_name,
    'specialty', c.specialty,
    'event_type', c.event_type,
    'event_format', c.event_format,
    'is_flagship', COALESCE(c.is_flagship, FALSE),
    'is_on_demand', COALESCE(c.is_on_demand, FALSE),
    'start_date', c.start_date,
    'end_date', c.end_date,
    'city', c.city,
    'region', c.region,
    'society', s.society,
    'schedule_type', c.schedule_type,
    'location_count', c.location_count,
    'location_sample', CASE WHEN c.schedule_type = 'sessions' THEN to_jsonb(c.location_sample) END,
    'description_excerpt', NULLIF(left(btrim(regexp_replace(COALESCE(c.description, ''), '\s+', ' ', 'g')), 300), ''),
    'may_be_cancelled', (c.cancel_notice IS NOT NULL),   -- 20261213000006: a flag only, never the notice text
    -- 20261231000001: the public abstract dates, the country, and whether a venue is stored (never which one).
    'country', c.country,
    'has_venue', (COALESCE(c.event_format, '') <> 'online' AND NULLIF(btrim(c.venue_name), '') IS NOT NULL),
    'abstract_deadline', c.abstract_deadline,
    'abstract_opens', COALESCE(c.abstract_opens, public.abstract_opens_in_note(c.abstract_deadline_note)),
    'abstract_opens_text', c.abstract_opens_text
  )
  FROM public.conferences c
  LEFT JOIN public.scraper_sources s ON s.id = c.source_id
  WHERE c.id = p_id AND c.archived = FALSE;
$$;
REVOKE ALL ON FUNCTION public.event_preview(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.event_preview(integer) TO anon, authenticated;


CREATE OR REPLACE FUNCTION public.public_abstract_deadlines()
RETURNS TABLE (
  id                integer,
  conference_name   text,
  specialty         text,
  society           text,
  start_date        date,
  end_date          date,
  city              text,
  country           text,
  event_format      text,
  abstract_deadline date,
  total_count       integer
)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  WITH calls AS (
    SELECT c.id, c.conference_name, c.specialty, s.society, c.start_date, c.end_date, c.city, c.country,
           c.event_format, c.abstract_deadline,
           (count(*) OVER ())::integer AS total_count,
           row_number() OVER (ORDER BY c.abstract_deadline ASC, c.start_date ASC NULLS LAST, c.id ASC) AS rn
      FROM public.conferences c
      LEFT JOIN public.scraper_sources s ON s.id = c.source_id
     WHERE c.archived = FALSE
       AND c.is_non_clinical = FALSE
       AND c.cancel_notice IS NULL
       AND c.abstract_open IS TRUE
       AND c.abstract_deadline >= current_date
       AND (c.start_date IS NULL OR c.start_date >= current_date OR c.end_date >= current_date)
  )
  SELECT k.id, k.conference_name, k.specialty, k.society, k.start_date, k.end_date, k.city, k.country,
         k.event_format, k.abstract_deadline, k.total_count
    FROM calls k
   WHERE k.rn <= public.landing_shown(k.total_count)
   ORDER BY k.rn
$$;
REVOKE ALL ON FUNCTION public.public_abstract_deadlines() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.public_abstract_deadlines() TO anon, authenticated, service_role;

CREATE OR REPLACE FUNCTION public.home_preview()
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  WITH live AS (
    SELECT c.id, c.conference_name, c.specialty, c.event_format, c.start_date,
           c.end_date, c.abstract_open, c.abstract_deadline, s.society,
           c.schedule_type, c.location_count
    FROM public.conferences c
    LEFT JOIN public.scraper_sources s ON s.id = c.source_id
    WHERE c.archived = FALSE
      AND c.is_non_clinical = FALSE
      AND (c.start_date IS NULL OR c.start_date >= current_date OR c.end_date >= current_date)
  ),
  month_rows AS (
    SELECT * FROM live
    WHERE start_date IS NOT NULL
      AND start_date <= (date_trunc('month', current_date) + interval '1 month' - interval '1 day')::date
      AND (end_date >= current_date OR (end_date IS NULL AND start_date >= current_date))
  ),
  closing AS (
    SELECT * FROM live WHERE abstract_open IS TRUE AND abstract_deadline >= current_date
  ),
  closing_window AS (
    SELECT * FROM closing WHERE abstract_deadline <= current_date + 14
  ),
  closing_list AS (
    SELECT id, conference_name, society, abstract_deadline
    FROM (
      SELECT * FROM closing_window
      UNION ALL
      SELECT * FROM closing WHERE NOT EXISTS (SELECT 1 FROM closing_window)
    ) u
    ORDER BY abstract_deadline ASC, id ASC
    LIMIT 5
  ),
  spec AS (
    SELECT specialty, count(*) AS n FROM live
    WHERE specialty IS NOT NULL AND specialty <> ''
    GROUP BY specialty ORDER BY n DESC, specialty ASC LIMIT 200
  ),
  soc AS (
    SELECT society, count(*) AS n FROM live
    WHERE society IS NOT NULL AND society <> ''
    GROUP BY society ORDER BY n DESC, society ASC LIMIT 40
  ),
  -- Ticket R-T4: the public pages' rows (landing_events, clinical page): same table rules + landing_window.
  landing_live AS (
    SELECT c.specialty, s.society
    FROM public.conferences c
    LEFT JOIN public.scraper_sources s ON s.id = c.source_id
    WHERE c.archived = FALSE
      AND c.is_non_clinical = FALSE
      AND public.landing_window(c.start_date, c.end_date, c.is_on_demand)
  ),
  landing_spec AS (
    SELECT specialty, count(*) AS n FROM landing_live
    WHERE specialty IS NOT NULL AND specialty <> ''
    GROUP BY specialty ORDER BY n DESC, specialty ASC LIMIT 400
  ),
  landing_soc AS (
    SELECT society, count(*) AS n FROM landing_live
    WHERE society IS NOT NULL AND society <> ''
    GROUP BY society ORDER BY n DESC, society ASC LIMIT 500
  ),
  -- Migrations 20261223000000 + 20261223000001: the homepage globe's cities (aggregate counts only, no venues):
  -- live, clinical, DATED upcoming or running events that are in person or hybrid, grouped by city AND country (two
  -- Cambridges stay apart), top 40.
  city_live AS (
    SELECT btrim(c.city) AS city, c.country
    FROM public.conferences c
    WHERE c.archived = FALSE
      AND c.is_non_clinical = FALSE
      AND c.start_date IS NOT NULL
      AND (c.start_date >= current_date OR c.end_date >= current_date)
      AND c.event_format IN ('in_person', 'hybrid')
      AND NULLIF(btrim(c.city), '') IS NOT NULL
      AND lower(btrim(c.city)) NOT IN ('tbc', 'tba', 'to be confirmed', 'to be announced', 'online', 'virtual')
  ),
  city_rank AS (
    SELECT city, country, count(*) AS n FROM city_live
    GROUP BY city, country ORDER BY n DESC, city ASC, country ASC NULLS LAST LIMIT 40
  )
  SELECT jsonb_build_object(
    'counts', jsonb_build_object(
      'events', (SELECT count(*) FROM live),
      'societies', (SELECT count(DISTINCT society) FROM live WHERE society IS NOT NULL AND society <> ''),
      'specialties', (SELECT count(DISTINCT specialty) FROM live WHERE specialty IS NOT NULL AND specialty <> ''),
      'closing_soon', (SELECT count(*) FROM closing_window),
      'this_month', (SELECT count(*) FROM month_rows),
      'online_this_month', (SELECT count(*) FROM month_rows WHERE event_format = 'online'),
      'active_sources', (SELECT count(*) FROM public.scraper_sources WHERE active = TRUE),
      'non_clinical', (SELECT count(*) FROM public.conferences c
                       WHERE c.archived = FALSE AND c.is_non_clinical = TRUE
                         AND (c.start_date IS NULL OR c.start_date >= current_date OR c.end_date >= current_date))
    ),
    'closing_soon', COALESCE((
      SELECT jsonb_agg(jsonb_build_object(
               'id', id, 'name', conference_name, 'society', society,
               'days_left', (abstract_deadline - current_date))
             ORDER BY abstract_deadline ASC, id ASC)
      FROM closing_list), '[]'::jsonb),
    'this_month', COALESCE((
      SELECT jsonb_agg(jsonb_build_object(
               'id', id, 'name', conference_name, 'society', society,
               'start_date', start_date, 'end_date', end_date,
               'schedule_type', schedule_type, 'location_count', location_count)
             ORDER BY start_date ASC, id ASC)
      FROM (SELECT * FROM month_rows ORDER BY start_date ASC, id ASC LIMIT 12) m), '[]'::jsonb),
    'specialties', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('specialty', specialty, 'count', n) ORDER BY n DESC, specialty ASC)
      FROM spec), '[]'::jsonb),
    'societies', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('society', society, 'count', n) ORDER BY n DESC, society ASC)
      FROM soc), '[]'::jsonb),
    'landing_specialties', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('specialty', specialty, 'count', n) ORDER BY n DESC, specialty ASC)
      FROM landing_spec), '[]'::jsonb),
    'landing_societies', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('society', society, 'count', n) ORDER BY n DESC, society ASC)
      FROM landing_soc), '[]'::jsonb),
    'cities', COALESCE((
      SELECT jsonb_agg(jsonb_build_object('city', city, 'country', country, 'count', n) ORDER BY n DESC, city ASC, country ASC NULLS LAST)
      FROM city_rank), '[]'::jsonb)
  );
$$;

REVOKE ALL ON FUNCTION public.home_preview() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.home_preview() TO anon, authenticated;

CREATE OR REPLACE FUNCTION public.sitemap_events()
RETURNS TABLE(id integer, updated_at timestamptz) LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT c.id, c.updated_at FROM public.conferences c
  WHERE c.archived = FALSE
    -- 20261231000001: a page with no summary, no abstract dates and no date or place is noindex (lib/event-metadata.ts).
    AND NOT (NULLIF(btrim(c.description), '') IS NULL
             AND c.abstract_deadline IS NULL AND c.abstract_opens IS NULL AND NULLIF(btrim(c.abstract_opens_text), '') IS NULL
             AND c.schedule_type IS NULL
             AND (c.start_date IS NULL OR (COALESCE(c.event_format, '') <> 'online' AND NULLIF(btrim(c.city), '') IS NULL)))
  ORDER BY c.updated_at DESC NULLS LAST, c.id DESC
  LIMIT 5000;
$$;
REVOKE ALL ON FUNCTION public.sitemap_events() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.sitemap_events() TO anon, authenticated;

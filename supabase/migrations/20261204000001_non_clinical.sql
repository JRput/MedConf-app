-- ============================================================
-- Non-clinical events (2026-12-04)  -- UX Brief A section 2, owner decision 1
-- Leadership/management and social/membership events are hidden by default behind
-- a "Non-clinical" switch. This migration is the DATA layer only:
--   1. public.is_non_clinical(title, specialty, event_type): the ONE SQL home of the
--      rule. The scraper's Python rule (medconf-scraper/extractors/non_clinical_rule.py)
--      must stay identical: same include / exclude regex, same raw-value list
--      (test_non_clinical_rule.py loads this file and asserts equality).
--   2. conferences.is_non_clinical boolean NOT NULL DEFAULT false, kept current by a
--      BEFORE INSERT OR UPDATE OF conference_name, specialty, event_type trigger.
--   3. Backfill of every row, and an index on (archived, is_non_clinical).
-- NOT touched here: directory_events view, directory_facets, home_preview,
-- supabase_schema.sql (a later ticket owns those). The column is additive: no reader
-- breaks. Idempotent to re-apply. No BEGIN/COMMIT (the applier wraps).
-- Rule edits: change the SQL below, re-run (CREATE OR REPLACE), re-run the backfill
-- UPDATE; keep the Python copy in lockstep.
-- ============================================================

SET LOCAL lock_timeout = '10s';

CREATE OR REPLACE FUNCTION public.is_non_clinical(p_title text, p_specialty text, p_event_type text)
RETURNS boolean LANGUAGE sql IMMUTABLE PARALLEL SAFE SET search_path = pg_catalog AS $f$
  SELECT lower(COALESCE(p_specialty, '')) = ANY (ARRAY['leadership & management', 'medical leadership', 'faculty & networking', 'finance & pensions', 'risk management', 'medico-legal', 'professionalism & ethics', 'wellbeing', 'leadership, management & professional practice']::text[])
      OR (COALESCE(p_title, '') ~* '(\y(christmas|xmas|festive|summer|winter|spring|autumn|holiday)\s+(lunch|dinner|party|drinks|social|celebration|supper|tea|fair|market)\y|\yretire(d|ment)\s+(members?|doctors?|fellows?|social|lunch|dinner|group)\y|\yretired\y.*\y(group|members?|social)\y|\yagm\y|\yannual\s+general\s+meeting\y|\ymembers?[''’]?s?[''’]?\s+(meeting|forum|evening|lunch|dinner|social|drinks|reception|celebration)\y|\ynetworking\s+(drinks|dinner|lunch|reception|social)\y|\yreceptions?\y|\ygala\y|\y(annual|charity|summer|winter|gala|president[''’]?s?|hospital)\s+ball\y|\yball\s+(20\d\d|night)\y|\ycarol\s+(service|concert|celebration)\y|\y(quiz|ceilidh|fundrais(er|ers|ing)|escape\s+room)\y|\yburns\s+(night|supper)\y|\y(wellbeing|charity|sponsored|fun)\s+(walk|run)\y|\yawards?\s+(ceremony|ceremonies|dinner|night|evening|lunch|presentation)\y|\ydinner\y|\ycelebration\y|\ysocial\y(?!\s+(care|work|media|prescribing|determinants?|inequalit\w+|justice|medicine|history|science|psychiatry|anxiety|communication|cognition|emotional)))'
          AND COALESCE(p_title, '') !~* '\y(symposi\w+|course|workshop|webinar|lecture|masterclass|scientific|abstracts?|clinical|research|study\s+day|training|teaching|update|seminar|guidelines?|surgery|surgical|cancer|oncology|cardiology|patient|simulation|exam\w*)\y'
          AND (COALESCE(p_title, '') !~* '\y(conference|congress)\y'
               OR COALESCE(p_title, '') ~* '\y(dinner|lunch|gala|ball|reception|drinks)\y'))
$f$;
REVOKE EXECUTE ON FUNCTION public.is_non_clinical(text, text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.is_non_clinical(text, text, text) TO service_role;

ALTER TABLE public.conferences ADD COLUMN IF NOT EXISTS is_non_clinical boolean NOT NULL DEFAULT false;

CREATE OR REPLACE FUNCTION public.conferences_set_is_non_clinical()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_catalog AS $t$
BEGIN
  NEW.is_non_clinical := public.is_non_clinical(NEW.conference_name, NEW.specialty, NEW.event_type);
  RETURN NEW;
END $t$;
REVOKE EXECUTE ON FUNCTION public.conferences_set_is_non_clinical() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.conferences_set_is_non_clinical() TO service_role;

DROP TRIGGER IF EXISTS conferences_set_is_non_clinical ON public.conferences;
CREATE TRIGGER conferences_set_is_non_clinical
  BEFORE INSERT OR UPDATE OF conference_name, specialty, event_type ON public.conferences
  FOR EACH ROW EXECUTE FUNCTION public.conferences_set_is_non_clinical();

-- Backfill (all rows, archived included, so an un-archived row is already right).
UPDATE public.conferences SET is_non_clinical = public.is_non_clinical(conference_name, specialty, event_type)
 WHERE is_non_clinical IS DISTINCT FROM public.is_non_clinical(conference_name, specialty, event_type);

CREATE INDEX IF NOT EXISTS conferences_archived_is_non_clinical_idx
  ON public.conferences (archived, is_non_clinical);

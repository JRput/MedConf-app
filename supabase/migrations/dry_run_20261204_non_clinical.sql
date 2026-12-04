-- GENERATED from 20261204000001_non_clinical.sql + checks (cat). Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes.

BEGIN;

-- ===== 20261204000001_non_clinical.sql =====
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


DO $chk$ BEGIN IF NOT COALESCE((SELECT ok FROM (SELECT public.is_non_clinical('Anything', 'Leadership & Management', NULL) AND public.is_non_clinical('Anything', 'wellbeing', 'course') AND NOT public.is_non_clinical('Leadership in Clinical Practice', 'Medical Education', 'course') AS ok) q LIMIT 1), false) THEN RAISE EXCEPTION 'dry-run check 20261204#1 FAILED'; END IF; END $chk$;
DO $chk$ BEGIN IF NOT COALESCE((SELECT ok FROM (SELECT public.is_non_clinical('Leadership in Clinical Practice', 'Leadership, Management & Professional Practice', NULL) AND NOT public.is_non_clinical('Leadership in Clinical Practice', 'Cardiology', NULL) AS ok) q LIMIT 1), false) THEN RAISE EXCEPTION 'dry-run check 20261204#2 FAILED'; END IF; END $chk$;
DO $chk$ BEGIN IF NOT COALESCE((SELECT ok FROM (SELECT bool_and(public.is_non_clinical(t, 'General Practice', 'conference')) AS ok FROM unnest(ARRAY['Later Career and Retired Members Festive Lunch', 'Mersey Registrars Festive Party 2026', 'RCGP Awards Evening | 29 January 2027', 'Intensive Care Society Annual Members Meeting 2026', 'College of ICM Annual Members’ Meeting', 'Athena Swan Ireland Awards Ceremony 2026', 'Society AGM 2027', 'Annual General Meeting of the Fellowship', 'Summer Drinks Reception', 'Annual Charity Ball', 'Pub Quiz for Trainees', 'Yorkshire IMG Social Dinner', 'Conference Dinner', 'Congress Gala Dinner']) t) q LIMIT 1), false) THEN RAISE EXCEPTION 'dry-run check 20261204#3 FAILED'; END IF; END $chk$;
DO $chk$ BEGIN IF NOT COALESCE((SELECT ok FROM (SELECT bool_and(NOT public.is_non_clinical(t, 'Cardiology', 'conference')) AS ok FROM unnest(ARRAY['Medical Education Conference', 'ESMO Congress 2027', 'Annual Conference and AGM', 'Congress Programme Update', 'Abstract Awards Session', 'Social Care and General Practice Update', 'Lunch and Learn - G6PD Deficiency and Diabetes Care', 'MRCP(UK) Diploma Ceremony', 'Oncology Awards session', 'Ball Lecture 2027', 'Dinner Symposium: Heart Failure', 'Quiz-based revision course', 'Reception of the Aortic Valve: a Surgical Update']) t) q LIMIT 1), false) THEN RAISE EXCEPTION 'dry-run check 20261204#4 FAILED'; END IF; END $chk$;
DO $chk$ BEGIN IF NOT COALESCE((SELECT ok FROM (SELECT public.is_non_clinical(NULL, NULL, NULL) = false AS ok) q LIMIT 1), false) THEN RAISE EXCEPTION 'dry-run check 20261204#5 FAILED'; END IF; END $chk$;
DO $chk$ BEGIN IF NOT COALESCE((SELECT ok FROM (SELECT NOT has_function_privilege('anon','public.is_non_clinical(text,text,text)','EXECUTE') AND NOT has_function_privilege('authenticated','public.is_non_clinical(text,text,text)','EXECUTE') AND has_function_privilege('service_role','public.is_non_clinical(text,text,text)','EXECUTE') AS ok) q LIMIT 1), false) THEN RAISE EXCEPTION 'dry-run check 20261204#6 FAILED'; END IF; END $chk$;
DO $chk$ BEGIN IF NOT COALESCE((SELECT ok FROM (SELECT (SELECT is_nullable='NO' AND column_default='false' FROM information_schema.columns WHERE table_schema='public' AND table_name='conferences' AND column_name='is_non_clinical') AS ok) q LIMIT 1), false) THEN RAISE EXCEPTION 'dry-run check 20261204#7 FAILED'; END IF; END $chk$;
DO $chk$ BEGIN IF NOT COALESCE((SELECT ok FROM (SELECT EXISTS (SELECT 1 FROM pg_trigger WHERE tgrelid='public.conferences'::regclass AND tgname='conferences_set_is_non_clinical' AND NOT tgisinternal) AS ok) q LIMIT 1), false) THEN RAISE EXCEPTION 'dry-run check 20261204#8 FAILED'; END IF; END $chk$;
DO $chk$ BEGIN IF NOT COALESCE((SELECT ok FROM (SELECT (SELECT count(*) FROM public.conferences WHERE is_non_clinical IS DISTINCT FROM public.is_non_clinical(conference_name, specialty, event_type)) = 0 AS ok) q LIMIT 1), false) THEN RAISE EXCEPTION 'dry-run check 20261204#9 FAILED'; END IF; END $chk$;
DO $chk$ BEGIN IF NOT COALESCE((SELECT ok FROM (SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND tablename='conferences' AND indexname='conferences_archived_is_non_clinical_idx') AS ok) q LIMIT 1), false) THEN RAISE EXCEPTION 'dry-run check 20261204#10 FAILED'; END IF; END $chk$;

-- Behaviour: trigger on insert and on update of each watched column; unrelated updates leave it alone.
DO $t$
DECLARE cid integer;
BEGIN
  INSERT INTO conferences (conference_name, source_url) VALUES ('dry-run Annual Awards Dinner', 'https://dry-run.invalid/nc1') RETURNING id INTO cid;
  IF NOT (SELECT is_non_clinical FROM conferences WHERE id = cid) THEN RAISE EXCEPTION 'N1: social title not flagged on insert'; END IF;
  UPDATE conferences SET conference_name = 'dry-run Heart Failure Update' WHERE id = cid;
  IF (SELECT is_non_clinical FROM conferences WHERE id = cid) THEN RAISE EXCEPTION 'N2: flag not cleared when title changes'; END IF;
  UPDATE conferences SET specialty = 'Medical Leadership' WHERE id = cid;
  IF NOT (SELECT is_non_clinical FROM conferences WHERE id = cid) THEN RAISE EXCEPTION 'N3: leadership specialty not flagged on update'; END IF;
  UPDATE conferences SET specialty = 'Medical Education' WHERE id = cid;
  IF (SELECT is_non_clinical FROM conferences WHERE id = cid) THEN RAISE EXCEPTION 'N4: medical-education must stay clinical'; END IF;
  INSERT INTO conferences (conference_name, source_url, specialty) VALUES ('dry-run Leadership in Clinical Practice', 'https://dry-run.invalid/nc2', 'Leadership & Management') RETURNING id INTO cid;
  IF NOT (SELECT is_non_clinical FROM conferences WHERE id = cid) THEN RAISE EXCEPTION 'N5: specialty route not flagged on insert'; END IF;
  INSERT INTO conferences (conference_name, source_url, specialty) VALUES ('dry-run Annual Conference and AGM', 'https://dry-run.invalid/nc3', 'Cardiology') RETURNING id INTO cid;
  IF (SELECT is_non_clinical FROM conferences WHERE id = cid) THEN RAISE EXCEPTION 'N6: conference+AGM must stay clinical'; END IF;
END $t$;

ROLLBACK;

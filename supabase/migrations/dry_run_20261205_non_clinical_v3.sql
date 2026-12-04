-- GENERATED from 20261205000001_non_clinical_v3.sql + checks. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes.

BEGIN;

-- ===== 20261205000001_non_clinical_v3.sql =====
-- ============================================================
-- Non-clinical rule v3 (2026-12-05) -- owner keywords: carols, mince pies, board meeting /
-- faculty board meeting. Re-defines public.is_non_clinical (v2 = 20261204000005, applied) and
-- re-runs the backfill. "board meeting" passes the meeting gate like an AGM. Python twin:
-- medconf-scraper/extractors/non_clinical_rule.py (test_non_clinical_rule.py parses this file).
-- Idempotent. No BEGIN/COMMIT (the applier wraps). Rollback: 20261205000001_rollback.sql.
-- ============================================================

SET LOCAL lock_timeout = '10s';

CREATE OR REPLACE FUNCTION public.is_non_clinical(p_title text, p_specialty text, p_event_type text)
RETURNS boolean LANGUAGE sql IMMUTABLE PARALLEL SAFE SET search_path = pg_catalog AS $f$
  SELECT (lower(COALESCE(p_specialty, '')) = ANY (ARRAY['leadership & management', 'medical leadership', 'faculty & networking', 'finance & pensions', 'risk management', 'medico-legal', 'professionalism & ethics', 'wellbeing', 'leadership, management & professional practice']::text[])
          AND COALESCE(p_title, '') !~* '\y(update\s+in\s+medicine|paces|h?mimms|major\s+incident|teach\w*|supervis\w*|educators?|trainers?|training|medicine|surgery|surgical|resuscitation|life\s+support|simulation|exam\w*|humanitarian)\y')
      OR (COALESCE(p_title, '') ~* '(\y(christmas|xmas|festive|summer|winter|spring|autumn|holiday)\s+(lunch|dinner|party|drinks|social|celebration|supper|tea|fair|market)\y|\yretire(d|ment)\s+(members?|doctors?|fellows?|social|lunch|dinner|group)\y|\yretired\y.*\y(group|members?|social)\y|\yagm\y|\yannual\s+general\s+meeting\y|\ymembers?[''’]?s?[''’]?\s+(meeting|forum|evening|lunch|dinner|social|drinks|reception|celebration)\y|\ynetworking\s+(drinks|dinner|lunch|reception|social|breakfast)\y|\yreceptions?\y(?!\s+(meeting|talk|debate|symposi\w*))|\ygala\y|\y(annual|charity|summer|winter|gala|president[''’]?s?|hospital)\s+ball\y|\yball\s+(20\d\d|night)\y|\ycarol\s+(service|concert|celebration)\y|\ycarols\y|\ymince\s+pies?\y|\y(faculty\s+)?board\s+meetings?\y|\y(quiz|ceilidh|fundrais(er|ers|ing)|escape\s+room)\y|\yburns\s+(night|supper)\y|\y(wellbeing|charity|sponsored|fun)\s+(walk|run)\y|\yawards?\s+(ceremony|ceremonies|dinner|night|evening|lunch|presentation)\y|\y(diploma|admissions?|graduation|degree|prize|medal)\s+ceremon(y|ies)\y|\ydinner\y(?!\s+(meeting|talk|debate|symposi\w*))|\ycelebration\y|\ysocial\y(?!\s+(care|work|media|prescribing|determinants?|inequalit\w+|justice|medicine|history|science|psychiatry|anxiety|communication|cognition|emotional)))'
          AND COALESCE(p_title, '') !~* '\y(symposi\w+|course|workshop|webinar|lecture|masterclass|scientific|abstracts?|clinical|research|study\s+day|training|teaching|updates?|seminar|guidelines?|surgery|surgical|cancer|oncology|cardiology|patient|simulation|exam\w*|talk|debate|grand\s+rounds|guidance|nice|diagnos\w*|case|advances|managing|insulin|antibiotic\w*)\y'
          AND (COALESCE(p_title, '') !~* '\ymeeting\y'
               OR COALESCE(p_title, '') ~* '\y(agm|annual\s+general\s+meeting|members?[''’]?s?[''’]?\s+meeting|board\s+meetings?|retired)\y')
          AND (COALESCE(p_title, '') !~* '\y(conference|congress)\y'
               OR COALESCE(p_title, '') ~* '\y(dinner|lunch|gala|ball|reception|drinks)\y'))
$f$;
REVOKE EXECUTE ON FUNCTION public.is_non_clinical(text, text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.is_non_clinical(text, text, text) TO service_role;

-- Re-backfill (all rows, archived included).
UPDATE public.conferences SET is_non_clinical = public.is_non_clinical(conference_name, specialty, event_type)
 WHERE is_non_clinical IS DISTINCT FROM public.is_non_clinical(conference_name, specialty, event_type);

-- ===== asserts =====
DO $$ BEGIN IF NOT COALESCE((SELECT bool_and(public.is_non_clinical(t, 'General Practice', 'conference')) AS ok FROM unnest(ARRAY['Carol Service', 'Christmas Carols and Mince Pies', 'Mince pies and mulled wine evening', 'Faculty Board Meeting', 'Board meeting – members only']) t), false) THEN RAISE EXCEPTION 'v3 check 1 failed'; END IF; END $$;
DO $$ BEGIN IF NOT COALESCE((SELECT bool_and(NOT public.is_non_clinical(t, 'Cardiology', 'conference')) AS ok FROM unnest(ARRAY['Carole Smith Memorial Lecture', 'Advisory board on sepsis guidelines', 'Pie charts in audit']) t), false) THEN RAISE EXCEPTION 'v3 check 2 failed'; END IF; END $$;
DO $$ BEGIN IF NOT COALESCE((SELECT bool_and(NOT public.is_non_clinical(t, 'Cardiology', 'conference')) AS ok FROM unnest(ARRAY['Dinner Meeting: Advances in Heart Failure', 'Spring Meeting and Dinner', 'Advisory board meeting on sepsis guidelines']) t), false) THEN RAISE EXCEPTION 'v3 check 3 failed'; END IF; END $$;
DO $$ BEGIN IF NOT COALESCE((SELECT public.is_non_clinical(NULL, NULL, NULL) = false AND public.is_non_clinical(NULL, 'Wellbeing', NULL) AS ok), false) THEN RAISE EXCEPTION 'v3 check 4 failed'; END IF; END $$;
DO $$ BEGIN IF NOT COALESCE((SELECT NOT has_function_privilege('anon','public.is_non_clinical(text,text,text)','EXECUTE') AND NOT has_function_privilege('authenticated','public.is_non_clinical(text,text,text)','EXECUTE') AND has_function_privilege('service_role','public.is_non_clinical(text,text,text)','EXECUTE') AS ok), false) THEN RAISE EXCEPTION 'v3 check 5 failed'; END IF; END $$;
DO $$ BEGIN IF NOT COALESCE((SELECT (SELECT count(*) FROM public.conferences WHERE is_non_clinical IS DISTINCT FROM public.is_non_clinical(conference_name, specialty, event_type)) = 0 AS ok), false) THEN RAISE EXCEPTION 'v3 check 6 failed'; END IF; END $$;

-- informational: live rows flagged after the re-backfill
SELECT count(*) AS live_non_clinical_after_v3 FROM public.conferences WHERE archived=false AND is_non_clinical;

ROLLBACK;

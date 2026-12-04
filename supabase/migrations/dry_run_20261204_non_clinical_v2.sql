-- GENERATED from 20261204000005_non_clinical_v2.sql + checks. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes.

BEGIN;

-- ===== 20261204000005_non_clinical_v2.sql =====
-- ============================================================
-- Non-clinical rule v2 (2026-12-04) -- fix wave after blind review failed UX-A acceptance A2.5
-- Re-defines public.is_non_clinical (created by 20261204000001, already applied) and re-runs
-- the backfill. Changes: (1) the specialty route is subject to a clinical-teaching title
-- exclusion (RCP/ALSG file clinical courses under "Medical Leadership"); (2) keyword route:
-- more exclusion words, a "meeting" gate, no bare "dinner/reception + meeting|talk|debate|
-- symposium", new catches (diploma/admission ceremony, networking breakfast).
-- The trigger, column and index from 0001 are unchanged. Python twin:
-- medconf-scraper/extractors/non_clinical_rule.py (test_non_clinical_rule.py parses this file).
-- Idempotent. No BEGIN/COMMIT (the applier wraps). Rollback: 20261204000005_rollback.sql.
-- ============================================================

SET LOCAL lock_timeout = '10s';

CREATE OR REPLACE FUNCTION public.is_non_clinical(p_title text, p_specialty text, p_event_type text)
RETURNS boolean LANGUAGE sql IMMUTABLE PARALLEL SAFE SET search_path = pg_catalog AS $f$
  SELECT (lower(COALESCE(p_specialty, '')) = ANY (ARRAY['leadership & management', 'medical leadership', 'faculty & networking', 'finance & pensions', 'risk management', 'medico-legal', 'professionalism & ethics', 'wellbeing', 'leadership, management & professional practice']::text[])
          AND COALESCE(p_title, '') !~* '\y(update\s+in\s+medicine|paces|h?mimms|major\s+incident|teach\w*|supervis\w*|educators?|trainers?|training|medicine|surgery|surgical|resuscitation|life\s+support|simulation|exam\w*|humanitarian)\y')
      OR (COALESCE(p_title, '') ~* '(\y(christmas|xmas|festive|summer|winter|spring|autumn|holiday)\s+(lunch|dinner|party|drinks|social|celebration|supper|tea|fair|market)\y|\yretire(d|ment)\s+(members?|doctors?|fellows?|social|lunch|dinner|group)\y|\yretired\y.*\y(group|members?|social)\y|\yagm\y|\yannual\s+general\s+meeting\y|\ymembers?[''’]?s?[''’]?\s+(meeting|forum|evening|lunch|dinner|social|drinks|reception|celebration)\y|\ynetworking\s+(drinks|dinner|lunch|reception|social|breakfast)\y|\yreceptions?\y(?!\s+(meeting|talk|debate|symposi\w*))|\ygala\y|\y(annual|charity|summer|winter|gala|president[''’]?s?|hospital)\s+ball\y|\yball\s+(20\d\d|night)\y|\ycarol\s+(service|concert|celebration)\y|\y(quiz|ceilidh|fundrais(er|ers|ing)|escape\s+room)\y|\yburns\s+(night|supper)\y|\y(wellbeing|charity|sponsored|fun)\s+(walk|run)\y|\yawards?\s+(ceremony|ceremonies|dinner|night|evening|lunch|presentation)\y|\y(diploma|admissions?|graduation|degree|prize|medal)\s+ceremon(y|ies)\y|\ydinner\y(?!\s+(meeting|talk|debate|symposi\w*))|\ycelebration\y|\ysocial\y(?!\s+(care|work|media|prescribing|determinants?|inequalit\w+|justice|medicine|history|science|psychiatry|anxiety|communication|cognition|emotional)))'
          AND COALESCE(p_title, '') !~* '\y(symposi\w+|course|workshop|webinar|lecture|masterclass|scientific|abstracts?|clinical|research|study\s+day|training|teaching|updates?|seminar|guidelines?|surgery|surgical|cancer|oncology|cardiology|patient|simulation|exam\w*|talk|debate|grand\s+rounds|guidance|nice|diagnos\w*|case|advances|managing|insulin|antibiotic\w*)\y'
          AND (COALESCE(p_title, '') !~* '\ymeeting\y'
               OR COALESCE(p_title, '') ~* '\y(agm|annual\s+general\s+meeting|members?[''’]?s?[''’]?\s+meeting|retired)\y')
          AND (COALESCE(p_title, '') !~* '\y(conference|congress)\y'
               OR COALESCE(p_title, '') ~* '\y(dinner|lunch|gala|ball|reception|drinks)\y'))
$f$;
REVOKE EXECUTE ON FUNCTION public.is_non_clinical(text, text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.is_non_clinical(text, text, text) TO service_role;

-- Re-backfill (all rows, archived included).
UPDATE public.conferences SET is_non_clinical = public.is_non_clinical(conference_name, specialty, event_type)
 WHERE is_non_clinical IS DISTINCT FROM public.is_non_clinical(conference_name, specialty, event_type);

-- ===== asserts (every title from the blind review) =====
DO $$ BEGIN IF NOT COALESCE((SELECT bool_and(NOT public.is_non_clinical(t, 'Medical Leadership', 'course')) AS ok FROM unnest(ARRAY['Update in medicine - Southampton 2027', 'Update in medicine - Cardiff 2027', 'Communication skills for PACES', 'Hospital Major Incident Medical Management and Support (HMIMMS)', 'Major Incident Medical Management and Support (MIMMS) — 2 Day Course', 'Effective teaching skills', 'On-the-job teaching', 'Clinical supervision', 'Educational Supervisor workshop and accreditation', 'Clinical and Educational Supervisor Training', 'Advanced skills for medical educators', 'Introduction to Humanitarian Healthcare Online Course']) t), false) THEN RAISE EXCEPTION 'v2 check 1 failed'; END IF; END $$;
DO $$ BEGIN IF NOT COALESCE((SELECT bool_and(public.is_non_clinical(t, 'Leadership & Management', 'course')) AS ok FROM unnest(ARRAY['Fundamentals of leading others', 'Mastering the transition to clinical director', 'Professional Passport: Leadership- Applying the Skills for Clinical Excellence', 'Educational Excellence Symposium 2026', 'Aurora 26/27 – North of England', 'Leadership Skills Workshop: Leading Transformative Conversations 2']) t), false) THEN RAISE EXCEPTION 'v2 check 2 failed'; END IF; END $$;
DO $$ BEGIN IF NOT COALESCE((SELECT bool_and(NOT public.is_non_clinical(t, 'Cardiology', 'conference')) AS ok FROM unnest(ARRAY['Dinner Meeting: Advances in Heart Failure', 'Evening Dinner Talk: Managing AF', 'Paediatric Dinner Debate: Antibiotics for Sepsis', 'Grand Rounds Reception and Case Presentations', 'Members'' Meeting: New NICE Guidance on Hypertension', 'Diabetes Celebration Day: Insulin Pump Updates', 'Quiz Night: Dermatology Spot Diagnoses', 'Spring Meeting and Dinner', 'Dinner Symposium on Sepsis', 'Gala Lecture', 'Breakfast CPD session']) t), false) THEN RAISE EXCEPTION 'v2 check 3 failed'; END IF; END $$;
DO $$ BEGIN IF NOT COALESCE((SELECT bool_and(public.is_non_clinical(t, 'General Practice', 'conference')) AS ok FROM unnest(ARRAY['Diploma Ceremony', 'Admission Ceremony', 'Networking breakfast', 'Conference Dinner', 'Congress Gala Dinner', 'Later Career and Retired Members Festive Lunch', 'Intensive Care Society Annual Members Meeting 2026', 'Annual General Meeting of the Fellowship']) t), false) THEN RAISE EXCEPTION 'v2 check 4 failed'; END IF; END $$;
DO $$ BEGIN IF NOT COALESCE((SELECT public.is_non_clinical(NULL, NULL, NULL) = false AND public.is_non_clinical(NULL, 'Wellbeing', NULL)), false) THEN RAISE EXCEPTION 'v2 check 5 failed'; END IF; END $$;
DO $$ BEGIN IF NOT COALESCE((SELECT NOT has_function_privilege('anon','public.is_non_clinical(text,text,text)','EXECUTE') AND NOT has_function_privilege('authenticated','public.is_non_clinical(text,text,text)','EXECUTE') AND has_function_privilege('service_role','public.is_non_clinical(text,text,text)','EXECUTE')), false) THEN RAISE EXCEPTION 'v2 check 6 failed'; END IF; END $$;
DO $$ BEGIN IF NOT COALESCE((SELECT (SELECT count(*) FROM public.conferences WHERE is_non_clinical IS DISTINCT FROM public.is_non_clinical(conference_name, specialty, event_type)) = 0), false) THEN RAISE EXCEPTION 'v2 check 7 failed'; END IF; END $$;

-- informational: live rows flagged after the re-backfill
SELECT count(*) AS live_non_clinical_after_v2 FROM public.conferences WHERE archived=false AND is_non_clinical;

ROLLBACK;

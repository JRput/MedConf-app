-- ============================================================
-- reminder_target includes today + non-clinical v4 (2026-12-05) -- UX Brief B review fixes.
--  1. public.reminder_target: a target that is TODAY is still valid (>= current_date) for abstract deadline,
--     earliest early-bird deadline and start date / next course session. Before, a save on D-1 after the daily run
--     scheduled a reminder for target D and the next resync_auto_reminders() computed NULL for D and cancelled it,
--     so the "ends today" reminder never fired. Same boundary as directory_events.next_early_bird_deadline and
--     fire_reminders.py. Every other rule unchanged (archived -> NULL, abstract_open IS TRUE, on-demand -> no start
--     reminder, course with sessions -> next session only, no start_date fallback when only past sessions exist).
--  2. public.is_non_clinical v4: clinical case-meeting exclusion (tumour/tumor board, MDT, multidisciplinary,
--     case review/discussion) so "Molecular Tumour Board Meeting 2027" stays clinical; "Faculty Board Meeting" and
--     "Board meeting - members only" stay non-clinical. Python twin: medconf-scraper/extractors/non_clinical_rule.py.
-- Idempotent. No BEGIN/COMMIT (the applier wraps). Rollback: 20261205000002_rollback.sql.
-- ============================================================

SET LOCAL lock_timeout = '10s';

CREATE OR REPLACE FUNCTION public.reminder_target(p_conference integer, p_type text)
RETURNS date
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_catalog
AS $$
  SELECT CASE p_type
    WHEN 'abstract_deadline' THEN
      CASE WHEN c.abstract_open IS TRUE AND c.abstract_deadline >= current_date
           THEN c.abstract_deadline END
    WHEN 'registration_deadline' THEN
      (SELECT MIN(pt.early_bird_deadline) FROM public.pricing_tiers pt
        WHERE pt.conference_id = c.id AND pt.early_bird_deadline >= current_date)
    WHEN 'conference_start' THEN
      CASE
        WHEN c.is_on_demand IS TRUE THEN NULL
        WHEN EXISTS (SELECT 1 FROM public.course_sessions cs WHERE cs.course_id = c.id)
          THEN (SELECT MIN(cs.start_date) FROM public.course_sessions cs
                 WHERE cs.course_id = c.id AND cs.start_date >= current_date)
        WHEN c.start_date >= current_date THEN c.start_date
      END
  END
  FROM public.conferences c
  WHERE c.id = p_conference AND c.archived = FALSE;
$$;
REVOKE ALL ON FUNCTION public.reminder_target(integer, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.reminder_target(integer, text) TO service_role;

CREATE OR REPLACE FUNCTION public.is_non_clinical(p_title text, p_specialty text, p_event_type text)
RETURNS boolean LANGUAGE sql IMMUTABLE PARALLEL SAFE SET search_path = pg_catalog AS $f$
  SELECT (lower(COALESCE(p_specialty, '')) = ANY (ARRAY['leadership & management', 'medical leadership', 'faculty & networking', 'finance & pensions', 'risk management', 'medico-legal', 'professionalism & ethics', 'wellbeing', 'leadership, management & professional practice']::text[])
          AND COALESCE(p_title, '') !~* '\y(update\s+in\s+medicine|paces|h?mimms|major\s+incident|teach\w*|supervis\w*|educators?|trainers?|training|medicine|surgery|surgical|resuscitation|life\s+support|simulation|exam\w*|humanitarian)\y')
      OR (COALESCE(p_title, '') ~* '(\y(christmas|xmas|festive|summer|winter|spring|autumn|holiday)\s+(lunch|dinner|party|drinks|social|celebration|supper|tea|fair|market)\y|\yretire(d|ment)\s+(members?|doctors?|fellows?|social|lunch|dinner|group)\y|\yretired\y.*\y(group|members?|social)\y|\yagm\y|\yannual\s+general\s+meeting\y|\ymembers?[''’]?s?[''’]?\s+(meeting|forum|evening|lunch|dinner|social|drinks|reception|celebration)\y|\ynetworking\s+(drinks|dinner|lunch|reception|social|breakfast)\y|\yreceptions?\y(?!\s+(meeting|talk|debate|symposi\w*))|\ygala\y|\y(annual|charity|summer|winter|gala|president[''’]?s?|hospital)\s+ball\y|\yball\s+(20\d\d|night)\y|\ycarol\s+(service|concert|celebration)\y|\ycarols\y|\ymince\s+pies?\y|\y(faculty\s+)?board\s+meetings?\y|\y(quiz|ceilidh|fundrais(er|ers|ing)|escape\s+room)\y|\yburns\s+(night|supper)\y|\y(wellbeing|charity|sponsored|fun)\s+(walk|run)\y|\yawards?\s+(ceremony|ceremonies|dinner|night|evening|lunch|presentation)\y|\y(diploma|admissions?|graduation|degree|prize|medal)\s+ceremon(y|ies)\y|\ydinner\y(?!\s+(meeting|talk|debate|symposi\w*))|\ycelebration\y|\ysocial\y(?!\s+(care|work|media|prescribing|determinants?|inequalit\w+|justice|medicine|history|science|psychiatry|anxiety|communication|cognition|emotional)))'
          AND COALESCE(p_title, '') !~* '\y(symposi\w+|course|workshop|webinar|lecture|masterclass|scientific|abstracts?|clinical|research|study\s+day|training|teaching|updates?|seminar|guidelines?|surgery|surgical|cancer|oncology|cardiology|patient|simulation|exam\w*|talk|debate|grand\s+rounds|guidance|nice|diagnos\w*|case|advances|managing|insulin|antibiotic\w*|tumou?r\s+board|mdt|multidisciplinary|case\s+(review|discussion))\y'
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

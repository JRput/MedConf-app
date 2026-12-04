-- GENERATED from 20261205000002_reminder_target_today_non_clinical_v4.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes.
-- Run as a role that can read every table and write auth.users (the applier / postgres).
-- Test user: a TEMPORARY row inserted into auth.users INSIDE this transaction (rolled back with it); test events are
-- synthetic conferences inserted inside the transaction too. resync_auto_reminders() also looks at every real scheduled
-- auto row; the asserts only inspect the temporary user's rows, and the whole transaction is rolled back.
-- Covers: reminder_target today-counts (abstract / earliest early bird / start / next course session), past -> NULL,
-- archived / on-demand / closed call / course-with-only-past-sessions unchanged, save -> scheduled_for today,
-- resync keeps (does not cancel) today-target rows, grants, the four tumour/MDT titles + faculty board meeting.

BEGIN;

-- ===== 20261205000002_reminder_target_today_non_clinical_v4.sql =====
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

-- ===== asserts =====
-- before/after snapshot of the one known boundary: pre-existing scheduled auto rows are NOT touched by the migration itself
-- (only a later resync_auto_reminders() run changes them), so no snapshot is needed here.

-- grants + signature unchanged
DO $$ BEGIN
  IF has_function_privilege('anon','public.reminder_target(integer,text)','EXECUTE')
     OR has_function_privilege('authenticated','public.reminder_target(integer,text)','EXECUTE')
     OR has_function_privilege('public','public.reminder_target(integer,text)','EXECUTE')
     OR NOT has_function_privilege('service_role','public.reminder_target(integer,text)','EXECUTE')
     OR has_function_privilege('anon','public.is_non_clinical(text,text,text)','EXECUTE')
     OR has_function_privilege('authenticated','public.is_non_clinical(text,text,text)','EXECUTE')
     OR NOT has_function_privilege('service_role','public.is_non_clinical(text,text,text)','EXECUTE')
  THEN RAISE EXCEPTION 'GRANT FAIL'; END IF;
  IF NOT (SELECT prosecdef FROM pg_proc WHERE pronamespace='public'::regnamespace AND proname='reminder_target' AND pronargs=2)
    THEN RAISE EXCEPTION 'reminder_target lost SECURITY DEFINER'; END IF;
  IF (SELECT count(*) FROM pg_proc WHERE pronamespace='public'::regnamespace AND proname IN ('reminder_target','is_non_clinical')) <> 2
    THEN RAISE EXCEPTION 'overload FAIL: CREATE OR REPLACE made a second function'; END IF;
  IF (SELECT prosrc FROM pg_proc WHERE pronamespace='public'::regnamespace AND proname='reminder_target') !~ '>= current_date'
    THEN RAISE EXCEPTION 'reminder_target source lacks >= current_date'; END IF;
END $$;

-- non-clinical: the four tumour/MDT titles are clinical, faculty board meetings are not
DO $$ BEGIN
  IF public.is_non_clinical('Molecular Tumour Board Meeting 2027', NULL, NULL)
     OR public.is_non_clinical('MDT board meeting', NULL, NULL)
     OR public.is_non_clinical('Tumor Board meeting', NULL, NULL)
     OR public.is_non_clinical('Virtual tumour board', NULL, NULL)
  THEN RAISE EXCEPTION 'NC FAIL: tumour board / MDT title caught as non-clinical'; END IF;
  IF NOT public.is_non_clinical('Faculty Board Meeting', NULL, NULL)
     OR NOT public.is_non_clinical('Board meeting – members only', NULL, NULL)
  THEN RAISE EXCEPTION 'NC FAIL: faculty board meeting no longer non-clinical'; END IF;
  IF NOT public.is_non_clinical('Christmas Carols and Mince Pies', NULL, NULL)
     OR public.is_non_clinical('Advisory board meeting on sepsis guidelines', NULL, NULL)
  THEN RAISE EXCEPTION 'NC FAIL: v3 behaviour regressed'; END IF;
  IF EXISTS (SELECT 1 FROM public.conferences WHERE is_non_clinical IS DISTINCT FROM public.is_non_clinical(conference_name, specialty, event_type))
    THEN RAISE EXCEPTION 'NC FAIL: backfill left a stale row'; END IF;
END $$;

-- fixtures
CREATE TEMP TABLE t_u (id uuid);
INSERT INTO t_u VALUES (gen_random_uuid());
INSERT INTO auth.users (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u;

CREATE TEMP TABLE t_ev (tag text PRIMARY KEY, id int);
-- T1 abstract deadline TODAY (open call) + early bird TODAY + start in 100 days
-- T2 starts TODAY
-- T3 course, sessions: yesterday + TODAY + in 50 days   -> next session = today
-- T4 course, only past sessions, start_date TODAY        -> no start reminder (no fallback to start_date)
-- T5 every date in the past                              -> all NULL
-- T6 archived, every date TODAY                          -> all NULL
-- T7 on-demand, start TODAY                              -> no start reminder
-- T8 abstract deadline TODAY but call closed (abstract_open false) -> NULL
INSERT INTO public.conferences (conference_name, source_url, start_date, abstract_open, abstract_deadline, is_on_demand, archived, event_type) VALUES
  ('DRYRUN T1 today deadlines', 'dryrun://t/t1', current_date + 100, true,  current_date,     false, false, 'conference'),
  ('DRYRUN T2 starts today',    'dryrun://t/t2', current_date,       false, NULL,              false, false, 'conference'),
  ('DRYRUN T3 course today',    'dryrun://t/t3', current_date - 5,   false, NULL,              false, false, 'course'),
  ('DRYRUN T4 course past',     'dryrun://t/t4', current_date,       false, NULL,              false, false, 'course'),
  ('DRYRUN T5 all past',        'dryrun://t/t5', current_date - 5,   true,  current_date - 1,  false, false, 'conference'),
  ('DRYRUN T6 archived',        'dryrun://t/t6', current_date,       true,  current_date,      false, true,  'conference'),
  ('DRYRUN T7 on demand',       'dryrun://t/t7', current_date,       false, NULL,              true,  false, 'conference'),
  ('DRYRUN T8 call closed',     'dryrun://t/t8', current_date + 100, false, current_date,      false, false, 'conference');
INSERT INTO t_ev SELECT right(source_url, 2), id FROM public.conferences WHERE source_url LIKE 'dryrun://t/t%';
INSERT INTO public.pricing_tiers (conference_id, tier_label, price_gbp, is_early_bird, early_bird_deadline)
SELECT (SELECT id FROM t_ev WHERE tag='t1'), 'Early bird today', 100, true, current_date
UNION ALL SELECT (SELECT id FROM t_ev WHERE tag='t1'), 'Early bird later', 120, true, current_date + 30
UNION ALL SELECT (SELECT id FROM t_ev WHERE tag='t5'), 'Early bird past', 100, true, current_date - 1
UNION ALL SELECT (SELECT id FROM t_ev WHERE tag='t6'), 'Early bird archived', 100, true, current_date;
INSERT INTO public.course_sessions (course_id, start_date) VALUES
  ((SELECT id FROM t_ev WHERE tag='t3'), current_date - 1),
  ((SELECT id FROM t_ev WHERE tag='t3'), current_date),
  ((SELECT id FROM t_ev WHERE tag='t3'), current_date + 50),
  ((SELECT id FROM t_ev WHERE tag='t4'), current_date - 10),
  ((SELECT id FROM t_ev WHERE tag='t4'), current_date - 2);

-- reminder_target: today counts, past does not, every other rule unchanged
DO $$
DECLARE
  t1 int := (SELECT id FROM t_ev WHERE tag='t1'); t2 int := (SELECT id FROM t_ev WHERE tag='t2');
  t3 int := (SELECT id FROM t_ev WHERE tag='t3'); t4 int := (SELECT id FROM t_ev WHERE tag='t4');
  t5 int := (SELECT id FROM t_ev WHERE tag='t5'); t6 int := (SELECT id FROM t_ev WHERE tag='t6');
  t7 int := (SELECT id FROM t_ev WHERE tag='t7'); t8 int := (SELECT id FROM t_ev WHERE tag='t8');
BEGIN
  IF public.reminder_target(t1,'abstract_deadline')     IS DISTINCT FROM current_date THEN RAISE EXCEPTION 'RT FAIL: abstract deadline today'; END IF;
  IF public.reminder_target(t1,'registration_deadline') IS DISTINCT FROM current_date THEN RAISE EXCEPTION 'RT FAIL: earliest early bird today'; END IF;
  IF public.reminder_target(t1,'conference_start')      IS DISTINCT FROM current_date + 100 THEN RAISE EXCEPTION 'RT FAIL: future start'; END IF;
  IF public.reminder_target(t2,'conference_start')      IS DISTINCT FROM current_date THEN RAISE EXCEPTION 'RT FAIL: start date today'; END IF;
  IF public.reminder_target(t3,'conference_start')      IS DISTINCT FROM current_date THEN RAISE EXCEPTION 'RT FAIL: next session today'; END IF;
  IF public.reminder_target(t4,'conference_start')      IS NOT NULL THEN RAISE EXCEPTION 'RT FAIL: course with only past sessions must not fall back to start_date'; END IF;
  IF public.reminder_target(t5,'abstract_deadline') IS NOT NULL OR public.reminder_target(t5,'registration_deadline') IS NOT NULL
     OR public.reminder_target(t5,'conference_start') IS NOT NULL THEN RAISE EXCEPTION 'RT FAIL: past targets must be NULL'; END IF;
  IF public.reminder_target(t6,'abstract_deadline') IS NOT NULL OR public.reminder_target(t6,'registration_deadline') IS NOT NULL
     OR public.reminder_target(t6,'conference_start') IS NOT NULL THEN RAISE EXCEPTION 'RT FAIL: archived must be NULL'; END IF;
  IF public.reminder_target(t7,'conference_start') IS NOT NULL THEN RAISE EXCEPTION 'RT FAIL: on-demand has no start reminder'; END IF;
  IF public.reminder_target(t8,'abstract_deadline') IS NOT NULL THEN RAISE EXCEPTION 'RT FAIL: abstract_open false must be NULL'; END IF;
END $$;

-- save as a temporary user: auto rows are scheduled for today, then survive a resync (the original bug cancelled them)
INSERT INTO public.saved_conferences (user_id, conference_id) SELECT (SELECT id FROM t_u), id FROM t_ev WHERE tag IN ('t1','t2','t3','t4','t5','t6','t7','t8');
DO $$
DECLARE u uuid := (SELECT id FROM t_u);
  t1 int := (SELECT id FROM t_ev WHERE tag='t1'); t2 int := (SELECT id FROM t_ev WHERE tag='t2'); t3 int := (SELECT id FROM t_ev WHERE tag='t3');
BEGIN
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=t1 AND reminder_type='abstract_deadline' AND source='auto'
        AND lead_time_days=7 AND status='scheduled' AND target_date=current_date AND scheduled_for=current_date) <> 1
    THEN RAISE EXCEPTION 'SAVE FAIL: abstract-deadline-today auto row'; END IF;
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=t1 AND reminder_type='registration_deadline' AND source='auto'
        AND lead_time_days=7 AND status='scheduled' AND target_date=current_date AND scheduled_for=current_date) <> 1
    THEN RAISE EXCEPTION 'SAVE FAIL: early-bird-today auto row'; END IF;
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=t2 AND reminder_type='conference_start' AND source='auto'
        AND lead_time_days=3 AND status='scheduled' AND target_date=current_date AND scheduled_for=current_date) <> 1
    THEN RAISE EXCEPTION 'SAVE FAIL: start-today auto row'; END IF;
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=t3 AND reminder_type='conference_start' AND source='auto'
        AND status='scheduled' AND target_date=current_date) <> 1
    THEN RAISE EXCEPTION 'SAVE FAIL: course next-session-today auto row'; END IF;
  -- t4/t5/t6 have no valid target of any type (no abstract, tiers or session/start target): no rows at all
  IF EXISTS (SELECT 1 FROM public.user_reminders WHERE user_id=u AND conference_id IN
        (SELECT id FROM t_ev WHERE tag IN ('t4','t5','t6')))
    THEN RAISE EXCEPTION 'SAVE FAIL: reminder created for a NULL-target event'; END IF;
  -- t8 has a valid FUTURE start (+100) so a start reminder is correct; only the closed-call abstract type is NULL
  IF EXISTS (SELECT 1 FROM public.user_reminders WHERE user_id=u AND conference_id=(SELECT id FROM t_ev WHERE tag='t8') AND reminder_type <> 'conference_start')
    THEN RAISE EXCEPTION 'SAVE FAIL: t8 closed call produced a non-start reminder'; END IF;
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND conference_id=(SELECT id FROM t_ev WHERE tag='t8') AND reminder_type='conference_start'
        AND source='auto' AND target_date=current_date+100) <> 1
    THEN RAISE EXCEPTION 'SAVE FAIL: t8 future start reminder'; END IF;
  IF EXISTS (SELECT 1 FROM public.user_reminders WHERE user_id=u AND conference_id=(SELECT id FROM t_ev WHERE tag='t7') AND reminder_type='conference_start')
    THEN RAISE EXCEPTION 'SAVE FAIL: on-demand start reminder'; END IF;
END $$;

SELECT * FROM public.resync_auto_reminders();
DO $$
DECLARE u uuid := (SELECT id FROM t_u);
BEGIN
  IF EXISTS (SELECT 1 FROM public.user_reminders WHERE user_id=u AND source='auto' AND status <> 'scheduled')
    THEN RAISE EXCEPTION 'RESYNC FAIL: a today-target auto reminder was cancelled'; END IF;
  IF (SELECT count(*) FROM public.user_reminders WHERE user_id=u AND source='auto' AND status='scheduled' AND target_date=current_date AND scheduled_for=current_date) <> 4
    THEN RAISE EXCEPTION 'RESYNC FAIL: expected 4 scheduled today rows (abstract, early bird, start T2, session T3)'; END IF;
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;

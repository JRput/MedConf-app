-- GENERATED from 20261205000006_description_quality.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Run as a role that can read every table and switch to anon / authenticated (the applier / postgres).
BEGIN;

CREATE TEMP TABLE _dq_before AS
SELECT
  (SELECT count(*) FROM public.conferences) AS n_conf,
  (SELECT count(*) FROM public.directory_events) AS n_events,
  md5(pg_get_functiondef('public.home_preview()'::regprocedure)) AS m_home,
  md5(pg_get_functiondef('public.event_preview(integer)'::regprocedure)) AS m_event,
  md5(pg_get_functiondef('public.sitemap_events()'::regprocedure)) AS m_sitemap,
  (SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='directory_events') AS view_cols;

-- ===== MIGRATION =====
ALTER TABLE public.conferences
  ADD COLUMN IF NOT EXISTS description_quality text,
  ADD COLUMN IF NOT EXISTS description_checked_at timestamptz;

-- ===== ASSERTS =====
DO $$
DECLARE b record; ok boolean;
BEGIN
  SELECT * INTO b FROM _dq_before;
  IF (SELECT count(*) FROM public.conferences) <> b.n_conf THEN RAISE EXCEPTION 'row count changed'; END IF;
  IF (SELECT count(*) FROM public.conferences WHERE description_quality IS NOT NULL OR description_checked_at IS NOT NULL) <> 0 THEN
    RAISE EXCEPTION 'new columns not NULL everywhere (no bulk change expected)'; END IF;
  IF (SELECT count(*) FROM public.directory_events) <> b.n_events THEN RAISE EXCEPTION 'view row count changed'; END IF;
  IF (SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='directory_events') <> b.view_cols THEN
    RAISE EXCEPTION 'view columns changed'; END IF;
  IF md5(pg_get_functiondef('public.home_preview()'::regprocedure)) <> b.m_home
     OR md5(pg_get_functiondef('public.event_preview(integer)'::regprocedure)) <> b.m_event
     OR md5(pg_get_functiondef('public.sitemap_events()'::regprocedure)) <> b.m_sitemap THEN
    RAISE EXCEPTION 'anon function definitions changed'; END IF;
  IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid='public.conferences'::regclass) OR NOT NOT EXISTS (SELECT 1 FROM pg_policy p WHERE p.polrelid='public.conferences'::regclass AND (0 = ANY(p.polroles) OR 'anon'::regrole::oid = ANY(p.polroles))) THEN RAISE EXCEPTION 'anon can read conferences rows'; END IF;
  IF (SELECT count(*) FROM information_schema.column_privileges WHERE table_schema='public' AND table_name='conferences'
        AND column_name IN ('description_quality','description_checked_at') AND grantee IN ('anon','PUBLIC')) <> 0 THEN
    RAISE EXCEPTION 'anon/PUBLIC column privilege on new columns'; END IF;
  RAISE NOTICE 'dry run asserts passed';
END $$;

-- ===== ROLLBACK SCRIPT works =====
ALTER TABLE public.conferences DROP COLUMN IF EXISTS description_quality, DROP COLUMN IF EXISTS description_checked_at;
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='conferences' AND column_name IN ('description_quality','description_checked_at')) THEN
    RAISE EXCEPTION 'rollback left columns'; END IF;
END $$;

ROLLBACK;

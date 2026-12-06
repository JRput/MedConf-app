-- GENERATED from 20261205000007_description_backups.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Failed assertions RAISE EXCEPTION (run with psql -v ON_ERROR_STOP=1; exit code non-zero on failure).
-- Run as a role that can read every table and switch to anon / authenticated (the applier / postgres).
BEGIN;

CREATE TEMP TABLE _db_before AS
SELECT
  (SELECT count(*) FROM public.conferences) AS n_conf,
  (SELECT count(*) FROM public.directory_events) AS n_events,
  md5(pg_get_functiondef('public.home_preview()'::regprocedure)) AS m_home,
  md5(pg_get_functiondef('public.event_preview(integer)'::regprocedure)) AS m_event,
  md5(pg_get_functiondef('public.sitemap_events()'::regprocedure)) AS m_sitemap,
  (SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='directory_events') AS view_cols;

-- ===== MIGRATION =====
CREATE TABLE IF NOT EXISTS public.description_backups (
  id              bigserial PRIMARY KEY,
  conference_id   integer NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  run_id          text NOT NULL,
  old_description text,
  old_quality     text,
  new_description text,
  new_quality     text,
  reason          text,
  created_at      timestamptz NOT NULL DEFAULT now(),
  expires_at      timestamptz NOT NULL DEFAULT now() + interval '30 days',
  restored_at     timestamptz
);
CREATE INDEX IF NOT EXISTS idx_description_backups_conference ON public.description_backups (conference_id);
CREATE INDEX IF NOT EXISTS idx_description_backups_run ON public.description_backups (run_id);
ALTER TABLE public.description_backups ENABLE ROW LEVEL SECURITY;   -- no policy: clients see nothing
REVOKE ALL ON TABLE public.description_backups FROM PUBLIC, anon, authenticated;
REVOKE ALL ON SEQUENCE public.description_backups_id_seq FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.description_backups TO service_role;
GRANT ALL ON SEQUENCE public.description_backups_id_seq TO service_role;

-- ===== ASSERTS =====
DO $$
DECLARE b record; cid integer; bid bigint;
BEGIN
  SELECT * INTO b FROM _db_before;
  IF (SELECT count(*) FROM public.conferences) <> b.n_conf THEN RAISE EXCEPTION 'conferences row count changed'; END IF;
  IF (SELECT count(*) FROM public.directory_events) <> b.n_events THEN RAISE EXCEPTION 'view row count changed'; END IF;
  IF (SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='directory_events') <> b.view_cols THEN
    RAISE EXCEPTION 'view columns changed'; END IF;
  IF md5(pg_get_functiondef('public.home_preview()'::regprocedure)) <> b.m_home
     OR md5(pg_get_functiondef('public.event_preview(integer)'::regprocedure)) <> b.m_event
     OR md5(pg_get_functiondef('public.sitemap_events()'::regprocedure)) <> b.m_sitemap THEN
    RAISE EXCEPTION 'anon function definitions changed'; END IF;
  IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid='public.description_backups'::regclass) THEN RAISE EXCEPTION 'RLS off'; END IF;
  IF EXISTS (SELECT 1 FROM pg_policy WHERE polrelid='public.description_backups'::regclass) THEN RAISE EXCEPTION 'unexpected policy'; END IF;
  IF has_table_privilege('anon','public.description_backups','SELECT') OR has_table_privilege('authenticated','public.description_backups','SELECT')
     OR has_table_privilege('anon','public.description_backups','INSERT') OR has_table_privilege('authenticated','public.description_backups','UPDATE')
     OR has_table_privilege('anon','public.description_backups','DELETE') THEN
    RAISE EXCEPTION 'anon/authenticated privilege on description_backups'; END IF;
  IF NOT (has_table_privilege('service_role','public.description_backups','INSERT') AND has_table_privilege('service_role','public.description_backups','UPDATE')
          AND has_table_privilege('service_role','public.description_backups','DELETE')) THEN
    RAISE EXCEPTION 'service_role lacks privilege'; END IF;
  IF (SELECT count(*) FROM public.description_backups) <> 0 THEN RAISE EXCEPTION 'table not empty'; END IF;

  -- behaviour: defaults, 30-day expiry, cascade delete
  SELECT id INTO cid FROM public.conferences LIMIT 1;
  IF cid IS NOT NULL THEN
    INSERT INTO public.description_backups (conference_id, run_id, old_description, new_description)
      VALUES (cid, 'dry-run', 'old', 'new') RETURNING id INTO bid;
    IF (SELECT expires_at - created_at FROM public.description_backups WHERE id = bid) <> interval '30 days' THEN
      RAISE EXCEPTION 'expires_at default is not 30 days'; END IF;
    IF (SELECT restored_at FROM public.description_backups WHERE id = bid) IS NOT NULL THEN
      RAISE EXCEPTION 'restored_at must default to NULL'; END IF;
    BEGIN
      INSERT INTO public.description_backups (conference_id, run_id) VALUES (-1, 'dry-run');
      RAISE EXCEPTION 'foreign key not enforced';
    EXCEPTION WHEN foreign_key_violation THEN NULL; END;
    DELETE FROM public.description_backups WHERE id = bid;
  END IF;
  RAISE NOTICE 'dry run asserts passed';
END $$;

-- ===== ROLLBACK SCRIPT works =====
DROP TABLE IF EXISTS public.description_backups;
DO $$ BEGIN
  IF to_regclass('public.description_backups') IS NOT NULL THEN RAISE EXCEPTION 'rollback left the table'; END IF;
END $$;

ROLLBACK;

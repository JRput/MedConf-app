-- GENERATED from 20261206000000_event_page_text.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Failed assertions RAISE EXCEPTION (apply_migration.py exits non-zero on failure).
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
CREATE TABLE IF NOT EXISTS public.event_page_text (
  conference_id    integer PRIMARY KEY REFERENCES public.conferences(id) ON DELETE CASCADE,
  url              text,
  how              text,                      -- scrape | httpx | browser | extractor:<Class> ...
  outcome          text NOT NULL,             -- last read: ok | no_usable_text | refused | fetch_failed
  detail           text,                      -- refusal / failure reason of the last read
  main_text        text,                      -- cleaned main content of the event's own page (last GOOD read)
  fingerprint      text,                      -- sha256 of the normalised main_text
  fetched_at       timestamptz NOT NULL DEFAULT now(),
  text_changed_at  timestamptz,               -- when the fingerprint last changed
  desc_fingerprint text,                      -- fingerprint the stored description was last decided against
  desc_outcome     text,                      -- rewritten | unchanged_ok | baseline_ok | blank | left:<code> | queued:<why> | flagged:<why>
  desc_decided_at  timestamptz
);
CREATE INDEX IF NOT EXISTS idx_event_page_text_desc_outcome ON public.event_page_text (desc_outcome);
ALTER TABLE public.event_page_text ENABLE ROW LEVEL SECURITY;   -- no policy: clients see nothing
REVOKE ALL ON TABLE public.event_page_text FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.event_page_text TO service_role;

-- ===== ASSERTS =====
DO $$
DECLARE b record; cid integer;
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
  IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid='public.event_page_text'::regclass) THEN RAISE EXCEPTION 'RLS off'; END IF;
  IF EXISTS (SELECT 1 FROM pg_policy WHERE polrelid='public.event_page_text'::regclass) THEN RAISE EXCEPTION 'unexpected policy'; END IF;
  IF has_table_privilege('anon','public.event_page_text','SELECT') OR has_table_privilege('authenticated','public.event_page_text','SELECT')
     OR has_table_privilege('anon','public.event_page_text','INSERT') OR has_table_privilege('authenticated','public.event_page_text','UPDATE')
     OR has_table_privilege('anon','public.event_page_text','DELETE') THEN
    RAISE EXCEPTION 'anon/authenticated privilege on event_page_text'; END IF;
  IF NOT (has_table_privilege('service_role','public.event_page_text','INSERT') AND has_table_privilege('service_role','public.event_page_text','UPDATE')
          AND has_table_privilege('service_role','public.event_page_text','DELETE')) THEN
    RAISE EXCEPTION 'service_role lacks privilege'; END IF;
  SELECT id INTO cid FROM public.conferences LIMIT 1;
  IF cid IS NOT NULL THEN
    INSERT INTO public.event_page_text (conference_id, outcome, main_text, fingerprint) VALUES (cid, 'ok', 'x', 'f');
    BEGIN
      INSERT INTO public.event_page_text (conference_id, outcome) VALUES (cid, 'ok');
      RAISE EXCEPTION 'primary key not enforced';
    EXCEPTION WHEN unique_violation THEN NULL; END;
    BEGIN
      INSERT INTO public.event_page_text (conference_id, outcome) VALUES (-1, 'ok');
      RAISE EXCEPTION 'foreign key not enforced';
    EXCEPTION WHEN foreign_key_violation THEN NULL; END;
    BEGIN
      UPDATE public.event_page_text SET outcome = NULL WHERE conference_id = cid;
      RAISE EXCEPTION 'outcome NOT NULL not enforced';
    EXCEPTION WHEN not_null_violation THEN NULL; END;
    DELETE FROM public.event_page_text WHERE conference_id = cid;
  END IF;
  RAISE NOTICE 'dry run asserts passed';
END $$;

-- ===== ROLLBACK SCRIPT works =====
DROP TABLE IF EXISTS public.event_page_text;
DO $$ BEGIN
  IF to_regclass('public.event_page_text') IS NOT NULL THEN RAISE EXCEPTION 'rollback left the table'; END IF;
END $$;

ROLLBACK;

-- GENERATED dry run of 20261206000001 (rolled back). Failed assertions RAISE EXCEPTION.
BEGIN;
CREATE TEMP TABLE _n AS SELECT count(*) AS n FROM public.event_page_text;
ALTER TABLE public.event_page_text ADD COLUMN IF NOT EXISTS desc_attempts smallint NOT NULL DEFAULT 0;
DO $$
DECLARE cid integer;
BEGIN
  IF (SELECT count(*) FROM public.event_page_text) <> (SELECT n FROM _n) THEN RAISE EXCEPTION 'row count changed'; END IF;
  IF EXISTS (SELECT 1 FROM public.event_page_text WHERE desc_attempts <> 0) THEN RAISE EXCEPTION 'default not 0'; END IF;
  SELECT c.id INTO cid FROM public.conferences c WHERE NOT EXISTS (SELECT 1 FROM public.event_page_text e WHERE e.conference_id = c.id) LIMIT 1;
  INSERT INTO public.event_page_text (conference_id, outcome) VALUES (cid, 'ok');
  IF (SELECT desc_attempts FROM public.event_page_text WHERE conference_id = cid) <> 0 THEN RAISE EXCEPTION 'insert default'; END IF;
  BEGIN
    UPDATE public.event_page_text SET desc_attempts = NULL WHERE conference_id = cid;
    RAISE EXCEPTION 'NOT NULL not enforced';
  EXCEPTION WHEN not_null_violation THEN NULL; END;
  IF has_table_privilege('anon','public.event_page_text','SELECT') THEN RAISE EXCEPTION 'anon can read'; END IF;
  RAISE NOTICE 'dry run asserts passed';
END $$;
ALTER TABLE public.event_page_text DROP COLUMN IF EXISTS desc_attempts;
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='event_page_text' AND column_name='desc_attempts') THEN RAISE EXCEPTION 'rollback left the column'; END IF;
END $$;
ROLLBACK;

-- GENERATED from 20261210000000_contract_flags.sql (+ _rollback.sql) + behaviour asserts. Rolled-back dry run: nothing persists.
-- Failed assertions RAISE EXCEPTION (apply_migration.py exits non-zero on failure). Run against production:
--   cd medconf-scraper && ./.venv/bin/python apply_migration.py ../supabase/migrations/dry_run_20261210.sql
-- (the script's final COMMIT is a no-op: this file ends in ROLLBACK; its "APPLIED" line only means the file ran to the end.)
BEGIN;

CREATE TEMP TABLE _db_before AS
SELECT
  (SELECT count(*) FROM public.conferences)    AS n_conf,
  (SELECT count(*) FROM public.pricing_tiers)  AS n_tiers,
  (SELECT count(*) FROM public.course_sessions) AS n_sessions,
  (SELECT count(*) FROM public.notifications)  AS n_notif,
  (SELECT count(*) FROM public.source_health)  AS n_health,
  (SELECT count(*) FROM pg_attribute WHERE attrelid='public.conferences'::regclass AND attnum>0 AND NOT attisdropped) AS conf_cols,
  (SELECT id FROM public.conferences ORDER BY id LIMIT 1) AS cid;

-- ===== MIGRATION =====
-- 20261210000000: Brief F (data accuracy) — persistent "kept unconfirmed" flags, ticket OR-TD (owner review 2026-12-10, Q6/Q8).
-- When the data contract keeps a stored value it could not confirm (stored_tiers_kept_unconfirmed / stored_value_kept_unconfirmed)
-- the writer (database.py, ticket OR-TA) records it here and deletes the row when a later read confirms the value. The nightly
-- source_health_report counts rows flagged for 7+ days (health page + admin notice). Nothing else changes.
--   * new service-only table contract_flags: RLS on, NO policy, no grant to PUBLIC/anon/authenticated
-- Additive, no backfill. Idempotent to re-apply. No BEGIN/COMMIT (the applier wraps it in one transaction).
SET LOCAL lock_timeout = '10s';

CREATE TABLE IF NOT EXISTS public.contract_flags (
  conference_id   integer NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  field           text NOT NULL,                       -- 'tiers' for prices, else the conference column / evidence field name
  source_id       integer NOT NULL,
  reason_code     text NOT NULL,                       -- e.g. stored_tiers_kept_unconfirmed, stored_value_kept_unconfirmed
  detail          text,
  stored_value    text,                                -- the value that was kept (service role only; never copied into the health payload)
  first_flagged_on date NOT NULL,                      -- unchanged while the flag stays open: the 7-night alarm counts from here
  last_flagged_on  date NOT NULL,
  updated_at      timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (conference_id, field)
);
CREATE INDEX IF NOT EXISTS idx_contract_flags_source ON public.contract_flags (source_id);

ALTER TABLE public.contract_flags ENABLE ROW LEVEL SECURITY;   -- no policy: clients see nothing
REVOKE ALL ON TABLE public.contract_flags FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.contract_flags TO service_role;

-- ===== ASSERTS: structure, nothing else changed =====
DO $$
DECLARE b record;
BEGIN
  SELECT * INTO b FROM _db_before;
  IF (SELECT count(*) FROM public.conferences) <> b.n_conf OR (SELECT count(*) FROM public.pricing_tiers) <> b.n_tiers
     OR (SELECT count(*) FROM public.course_sessions) <> b.n_sessions OR (SELECT count(*) FROM public.notifications) <> b.n_notif
     OR (SELECT count(*) FROM public.source_health) <> b.n_health THEN RAISE EXCEPTION 'a row count changed'; END IF;
  IF (SELECT count(*) FROM pg_attribute WHERE attrelid='public.conferences'::regclass AND attnum>0 AND NOT attisdropped) <> b.conf_cols THEN
    RAISE EXCEPTION 'conferences columns changed'; END IF;
  IF (SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='contract_flags') <> 9 THEN RAISE EXCEPTION 'contract_flags should have 9 columns'; END IF;
  IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid='public.contract_flags'::regclass) THEN RAISE EXCEPTION 'RLS off'; END IF;
  IF EXISTS (SELECT 1 FROM pg_policy WHERE polrelid='public.contract_flags'::regclass) THEN RAISE EXCEPTION 'unexpected policy'; END IF;
  IF (SELECT bool_or(has_table_privilege(r, 'public.contract_flags', 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')) FROM (VALUES ('anon'),('authenticated')) AS x(r)) THEN
    RAISE EXCEPTION 'anon/authenticated privilege on contract_flags'; END IF;
  IF NOT (has_table_privilege('service_role','public.contract_flags','SELECT') AND has_table_privilege('service_role','public.contract_flags','INSERT')
          AND has_table_privilege('service_role','public.contract_flags','UPDATE') AND has_table_privilege('service_role','public.contract_flags','DELETE')) THEN
    RAISE EXCEPTION 'service_role lacks privilege'; END IF;
  IF (SELECT count(*) FROM public.contract_flags) <> 0 THEN RAISE EXCEPTION 'contract_flags was backfilled'; END IF;
  RAISE NOTICE 'structure asserts passed';
END $$;

-- ===== ASSERTS: service role writes, PK, cascade; anon / authenticated cannot read or write =====
DO $$
DECLARE b record; who text; caught boolean; n integer; ts timestamptz;
BEGIN
  SELECT * INTO b FROM _db_before;
  IF b.cid IS NULL THEN RAISE EXCEPTION 'no conference to attach a flag to'; END IF;
  SET LOCAL ROLE service_role;
  INSERT INTO public.contract_flags (conference_id, field, source_id, reason_code, detail, stored_value, first_flagged_on, last_flagged_on)
    VALUES (b.cid, 'tiers', 14, 'stored_tiers_kept_unconfirmed', 'd', 'GBP 100', current_date - 7, current_date);
  UPDATE public.contract_flags SET last_flagged_on = current_date, updated_at = now() WHERE conference_id = b.cid AND field = 'tiers';
  SELECT count(*), max(updated_at) INTO n, ts FROM public.contract_flags WHERE conference_id = b.cid;
  RESET ROLE;
  IF n <> 1 OR ts IS NULL THEN RAISE EXCEPTION 'service_role insert/select failed (%)', n; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.contract_flags (conference_id, field, source_id, reason_code, first_flagged_on, last_flagged_on)
          VALUES (b.cid, 'tiers', 14, 'x', current_date, current_date); EXCEPTION WHEN unique_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'primary key (conference_id, field) not enforced'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.contract_flags (conference_id, field, source_id, reason_code, first_flagged_on, last_flagged_on)
          VALUES (-1, 'tiers', 14, 'x', current_date, current_date); EXCEPTION WHEN foreign_key_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'foreign key to conferences not enforced'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.contract_flags (conference_id, field, source_id, reason_code, first_flagged_on)
          VALUES (b.cid, 'venue_name', 14, 'x', current_date); EXCEPTION WHEN not_null_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'last_flagged_on should be NOT NULL'; END IF;

  FOREACH who IN ARRAY ARRAY['anon', 'authenticated'] LOOP
    caught := FALSE;
    EXECUTE format('SET LOCAL ROLE %I', who);
    BEGIN PERFORM count(*) FROM public.contract_flags; EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
    RESET ROLE;
    IF NOT caught THEN RAISE EXCEPTION '% could SELECT contract_flags', who; END IF;
    caught := FALSE;
    EXECUTE format('SET LOCAL ROLE %I', who);
    BEGIN DELETE FROM public.contract_flags; EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
    RESET ROLE;
    IF NOT caught THEN RAISE EXCEPTION '% could DELETE contract_flags', who; END IF;
    caught := FALSE;
    EXECUTE format('SET LOCAL ROLE %I', who);
    BEGIN INSERT INTO public.contract_flags (conference_id, field, source_id, reason_code, first_flagged_on, last_flagged_on)
            VALUES (b.cid, 'city', 14, 'x', current_date, current_date); EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
    RESET ROLE;
    IF NOT caught THEN RAISE EXCEPTION '% could INSERT contract_flags', who; END IF;
  END LOOP;
  RAISE NOTICE 'access asserts passed';
END $$;

-- ===== ASSERTS: deleting a conference removes its flags (cascade) =====
DO $$
DECLARE n integer;
BEGIN
  INSERT INTO public.conferences (conference_name, source_url) VALUES ('dry-run cascade probe', 'https://example.invalid/dry-run-20261210');
  INSERT INTO public.contract_flags (conference_id, field, source_id, reason_code, first_flagged_on, last_flagged_on)
    SELECT id, 'city', 14, 'stored_value_kept_unconfirmed', current_date, current_date FROM public.conferences WHERE source_url = 'https://example.invalid/dry-run-20261210';
  DELETE FROM public.conferences WHERE source_url = 'https://example.invalid/dry-run-20261210';
  SELECT count(*) INTO n FROM public.contract_flags WHERE field = 'city';
  IF n <> 0 THEN RAISE EXCEPTION 'cascade left % flag(s)', n; END IF;
  RAISE NOTICE 'cascade asserts passed';
END $$;

-- ===== ROLLBACK SCRIPT works and restores the live state =====
-- Rollback of 20261210000000_contract_flags.sql. Drops the flag table (derived data: the next contract read re-creates every
-- flag that still applies; the stored values themselves live in conferences / pricing_tiers and are untouched).
SET LOCAL lock_timeout = '10s';
DROP TABLE IF EXISTS public.contract_flags;

DO $$
DECLARE b record;
BEGIN
  SELECT * INTO b FROM _db_before;
  IF to_regclass('public.contract_flags') IS NOT NULL THEN RAISE EXCEPTION 'rollback left the table'; END IF;
  IF (SELECT count(*) FROM public.conferences) <> b.n_conf OR (SELECT count(*) FROM public.pricing_tiers) <> b.n_tiers
     OR (SELECT count(*) FROM public.notifications) <> b.n_notif THEN RAISE EXCEPTION 'rollback changed row counts'; END IF;
  RAISE NOTICE 'rollback asserts passed';
END $$;

ROLLBACK;

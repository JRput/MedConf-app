-- GENERATED from 20261208000000_data_accuracy.sql (+ _rollback.sql) + behaviour asserts. Rolled-back dry run: nothing persists.
-- Failed assertions RAISE EXCEPTION (apply_migration.py exits non-zero on failure). Run against production:
--   cd medconf-scraper && ./.venv/bin/python apply_migration.py ../supabase/migrations/dry_run_20261208.sql
-- (the script's final COMMIT is a no-op: this file ends in ROLLBACK; its "APPLIED" line only means the file ran to the end.)
BEGIN;

CREATE TEMP TABLE _db_before AS
SELECT
  (SELECT count(*) FROM public.conferences)    AS n_conf,
  (SELECT count(*) FROM public.pricing_tiers)  AS n_tiers,
  (SELECT count(*) FROM public.course_sessions) AS n_sessions,
  (SELECT count(*) FROM public.notifications)  AS n_notif,
  (SELECT count(*) FROM public.scraper_sources) AS n_sources,
  (SELECT count(*) FROM public.directory_events) AS n_events,
  md5(pg_get_functiondef('public.home_preview()'::regprocedure)) AS m_home,
  md5(pg_get_functiondef('public.event_preview(integer)'::regprocedure)) AS m_event,
  md5(pg_get_functiondef('public.sitemap_events()'::regprocedure)) AS m_sitemap,
  md5(pg_get_functiondef('public.remediator_insert_tiers_if_empty(integer,jsonb)'::regprocedure)) AS m_ins,
  md5(pg_get_functiondef('public.remediator_replace_tiers_if_zero_or_generic(bigint,jsonb)'::regprocedure)) AS m_rep,
  (SELECT array_agg(proacl::text ORDER BY proname) FROM pg_proc WHERE proname IN ('remediator_insert_tiers_if_empty','remediator_replace_tiers_if_zero_or_generic')) AS acl_rpcs,
  (SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname='notifications_type_check' AND conrelid='public.notifications'::regclass) AS c_notif,
  (SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='directory_events') AS view_cols,
  (SELECT count(*) FROM pg_attribute WHERE attrelid='public.conferences'::regclass AND attnum>0 AND NOT attisdropped) AS conf_cols,
  (SELECT count(*) FROM pg_attribute WHERE attrelid='public.pricing_tiers'::regclass AND attnum>0 AND NOT attisdropped) AS tier_cols,
  (SELECT id FROM public.conferences c WHERE NOT EXISTS (SELECT 1 FROM public.pricing_tiers p WHERE p.conference_id=c.id) ORDER BY id LIMIT 1) AS cid_notiers,
  (SELECT id FROM public.user_profiles WHERE is_admin ORDER BY id LIMIT 1) AS admin_id,
  (SELECT id FROM public.user_profiles WHERE NOT COALESCE(is_admin, false) ORDER BY id LIMIT 1) AS plain_id;

-- ===== MIGRATION =====
-- 20261208000000: Brief F (data accuracy) database layer — mission MISSION_BOARD_DATA_ACCURACY.md, ticket T1.
-- Additive only: no existing row is changed, nothing is backfilled (new columns stay NULL = unknown).
--   * conferences:   detail_hash, last_detail_attempt_at, last_detail_outcome, field_evidence, organiser_name  (F1, F3)
--   * pricing_tiers: evidence_text (<= 400 chars; the exact page text a price was read from)                  (F3)
--   * both tier RPCs also store evidence_text (every provenance rule otherwise byte-for-byte as before)       (F3)
--   * new service-only tables: data_quarantine (F3), field_checks (F5), contradiction_runs (F5),
--     source_shape_runs (F6), source_health (F9): RLS on, NO policy, no grant to PUBLIC/anon/authenticated
--   * admin_source_health(): the only read path of source_health for the website (F9), is_admin() check inside
--   * notifications.type CHECK gains 'source_health' (weekly admin digest, F9)
-- Idempotent to re-apply. No BEGIN/COMMIT (the applier wraps it in one transaction).
SET LOCAL lock_timeout = '10s';

-- ===== 1. conferences =====
ALTER TABLE public.conferences
  ADD COLUMN IF NOT EXISTS detail_hash TEXT,                     -- sha256 of the extracted detail payload + CONTRACT_VERSION (unchanged => skip the write, bump last_detail_at)
  ADD COLUMN IF NOT EXISTS last_detail_attempt_at TIMESTAMPTZ,   -- last re-read attempt, successful or not (last_detail_at stays "last successful read")
  ADD COLUMN IF NOT EXISTS last_detail_outcome TEXT
    CONSTRAINT conferences_last_detail_outcome_check CHECK (last_detail_outcome IS NULL OR last_detail_outcome IN ('ok','failed','blocked','error_page')),
  ADD COLUMN IF NOT EXISTS field_evidence JSONB,                 -- per-field evidence, see COMMENT
  ADD COLUMN IF NOT EXISTS organiser_name TEXT;                  -- the event's real organiser as named on its own page (not the listing source)
COMMENT ON COLUMN public.conferences.field_evidence IS
  '{field: {text (<=200 chars, exact page text), url, identity (own_page|strong), method (extractor|structured|discovery|remediator|vision|llm), at}}';

-- ===== 2. pricing_tiers =====
ALTER TABLE public.pricing_tiers
  ADD COLUMN IF NOT EXISTS evidence_text TEXT
    CONSTRAINT pricing_tiers_evidence_text_check CHECK (evidence_text IS NULL OR char_length(evidence_text) <= 400);

-- ===== 3. tier RPCs: also store evidence_text (left(…, 400) so an over-long snippet is cut, never a failed write) =====
CREATE OR REPLACE FUNCTION public.remediator_insert_tiers_if_empty(p_conference_id INTEGER, p_tiers JSONB)
RETURNS INTEGER LANGUAGE plpgsql SET search_path = public AS $$
DECLARE
  t JSONB;
  n INTEGER := 0;
BEGIN
  -- Provenance gate (2026-10-31): every tier must carry evidence_identity own_page|strong AND a non-empty evidence_url.
  FOR t IN SELECT * FROM jsonb_array_elements(COALESCE(p_tiers, '[]'::jsonb)) LOOP
    IF COALESCE(t ->> 'evidence_identity', '') NOT IN ('own_page', 'strong')
       OR NULLIF(t ->> 'evidence_url', '') IS NULL THEN
      RAISE EXCEPTION 'provenance_rejected: %', COALESCE(t ->> 'tier_label', '');
    END IF;
  END LOOP;
  PERFORM 1 FROM conferences WHERE id = p_conference_id FOR UPDATE;
  IF NOT FOUND THEN
    RETURN 0;
  END IF;
  IF EXISTS (SELECT 1 FROM pricing_tiers WHERE conference_id = p_conference_id) THEN
    RETURN 0;
  END IF;
  FOR t IN SELECT * FROM jsonb_array_elements(COALESCE(p_tiers, '[]'::jsonb)) LOOP
    IF NULLIF(t ->> 'tier_label', '') IS NULL OR NULLIF(t ->> 'price_gbp', '') IS NULL THEN
      CONTINUE;
    END IF;
    INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency, is_early_bird, early_bird_deadline,
                               evidence_url, evidence_identity, written_by, evidence_text)
    VALUES (p_conference_id, t ->> 'tier_label', (t ->> 'price_gbp')::numeric,
            COALESCE(NULLIF(t ->> 'currency', ''), 'GBP'),
            COALESCE((t ->> 'is_early_bird')::boolean, FALSE),
            NULLIF(t ->> 'early_bird_deadline', '')::date,
            NULLIF(t ->> 'evidence_url', ''), t ->> 'evidence_identity', NULLIF(t ->> 'written_by', ''),
            left(NULLIF(t ->> 'evidence_text', ''), 400));
    n := n + 1;
  END LOOP;
  RETURN n;
END $$;
REVOKE EXECUTE ON FUNCTION public.remediator_insert_tiers_if_empty(INTEGER, JSONB) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.remediator_insert_tiers_if_empty(INTEGER, JSONB) TO service_role;

CREATE OR REPLACE FUNCTION public.remediator_replace_tiers_if_zero_or_generic(p_conference_id bigint, p_tiers jsonb)
RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_catalog AS $$
DECLARE
  t jsonb;
  v jsonb := '[]'::jsonb;
  n_exist integer;
  n_zero integer;
  one_label text;
  price numeric;
  cur text;
  dl date;
  any_pos boolean := FALSE;
  n integer := 0;
BEGIN
  -- Provenance gate (2026-10-31): every tier must carry evidence_identity own_page|strong AND a non-empty evidence_url.
  FOR t IN SELECT * FROM jsonb_array_elements(COALESCE(p_tiers, '[]'::jsonb)) LOOP
    IF COALESCE(t ->> 'evidence_identity', '') NOT IN ('own_page', 'strong')
       OR NULLIF(t ->> 'evidence_url', '') IS NULL THEN
      RAISE EXCEPTION 'provenance_rejected: %', COALESCE(t ->> 'tier_label', '');
    END IF;
  END LOOP;

  PERFORM 1 FROM conferences WHERE id = p_conference_id FOR UPDATE;
  IF NOT FOUND THEN RETURN 0; END IF;

  SELECT count(*), count(*) FILTER (WHERE price_gbp = 0), min(tier_label)
    INTO n_exist, n_zero, one_label
    FROM pricing_tiers WHERE conference_id = p_conference_id;
  IF n_exist = 0 THEN RETURN 0; END IF;
  IF NOT (n_zero = n_exist
          OR (n_exist = 1 AND lower(regexp_replace(btrim(one_label), '\s+', ' ', 'g'))
              IN ('standard','registration','registration fee','fee','fees','price','course fee','delegate'))) THEN
    RETURN 0;
  END IF;

  FOR t IN SELECT * FROM jsonb_array_elements(COALESCE(p_tiers, '[]'::jsonb)) LOOP
    BEGIN
      IF NULLIF(btrim(t ->> 'tier_label'), '') IS NULL THEN CONTINUE; END IF;
      IF COALESCE(t ->> 'price_gbp', '') !~ '^\d{1,8}(\.\d{1,2})?$' THEN CONTINUE; END IF;
      cur := upper(btrim(COALESCE(t ->> 'currency', '')));
      IF cur !~ '^[A-Z]{3}$' THEN CONTINUE; END IF;   -- no GBP default, ever
      price := (t ->> 'price_gbp')::numeric;
      dl := NULL;
      IF COALESCE(t ->> 'early_bird_deadline', '') ~ '^\d{4}-\d{2}-\d{2}$' THEN
        BEGIN
          dl := (t ->> 'early_bird_deadline')::date;
        EXCEPTION WHEN others THEN
          dl := NULL;   -- an impossible date (2027-02-31) drops the deadline, never the tier
        END;
      END IF;
      IF price > 0 THEN any_pos := TRUE; END IF;
      v := v || jsonb_build_array(jsonb_build_object(
             'l', btrim(t ->> 'tier_label'), 'p', price, 'c', cur,
             'e', COALESCE((t ->> 'is_early_bird')::boolean, FALSE), 'd', dl,
             'u', NULLIF(t ->> 'evidence_url', ''), 'i', t ->> 'evidence_identity',
             'w', NULLIF(t ->> 'written_by', ''),
             'x', left(NULLIF(t ->> 'evidence_text', ''), 400)));
    EXCEPTION WHEN others THEN
      CONTINUE;   -- bad boolean: skip this tier only (a bad date only nulls the deadline)
    END;
  END LOOP;
  IF NOT any_pos THEN RETURN 0; END IF;

  DELETE FROM pricing_tiers WHERE conference_id = p_conference_id;
  FOR t IN SELECT * FROM jsonb_array_elements(v) LOOP
    INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency, is_early_bird, early_bird_deadline,
                               evidence_url, evidence_identity, written_by, evidence_text)
    VALUES (p_conference_id, t ->> 'l', (t ->> 'p')::numeric, t ->> 'c', (t ->> 'e')::boolean,
            NULLIF(t ->> 'd', 'null')::date, t ->> 'u', t ->> 'i', t ->> 'w', t ->> 'x');
    n := n + 1;
  END LOOP;
  RETURN n;
END $$;
REVOKE EXECUTE ON FUNCTION public.remediator_replace_tiers_if_zero_or_generic(bigint, jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.remediator_replace_tiers_if_zero_or_generic(bigint, jsonb) TO service_role;

-- ===== 4. data_quarantine: every removed / replaced value, kept 30 days, restorable per source / reason / run =====
CREATE TABLE IF NOT EXISTS public.data_quarantine (
  id            bigserial PRIMARY KEY,
  run_id        text NOT NULL,
  source_id     integer,
  table_name    text NOT NULL CHECK (table_name IN ('conferences','pricing_tiers','course_sessions')),
  row_id        text,                -- conferences / pricing_tiers: the id as text; course_sessions: the session's UUID
  conference_id integer,
  field         text,
  old_value     jsonb,
  new_value     jsonb,
  reason_code   text NOT NULL,
  writer        text,
  removed_at    timestamptz NOT NULL DEFAULT now(),
  expires_at    timestamptz NOT NULL DEFAULT now() + interval '30 days',
  restored_at   timestamptz
);
CREATE INDEX IF NOT EXISTS idx_data_quarantine_source_removed ON public.data_quarantine (source_id, removed_at);
CREATE INDEX IF NOT EXISTS idx_data_quarantine_reason ON public.data_quarantine (reason_code);
CREATE INDEX IF NOT EXISTS idx_data_quarantine_run ON public.data_quarantine (run_id);
CREATE INDEX IF NOT EXISTS idx_data_quarantine_conference ON public.data_quarantine (conference_id);

-- ===== 5. field_checks: nightly accuracy sample verdicts =====
CREATE TABLE IF NOT EXISTS public.field_checks (
  id            bigserial PRIMARY KEY,
  run_id        text NOT NULL,
  checked_at    timestamptz NOT NULL DEFAULT now(),
  conference_id integer,
  source_id     integer,
  field         text NOT NULL,
  verdict       text NOT NULL CHECK (verdict IN ('match','mismatch','unverifiable')),
  stored_value  text,
  page_value    text,
  detail        text,
  method        text
);
CREATE INDEX IF NOT EXISTS idx_field_checks_source_checked ON public.field_checks (source_id, checked_at);
CREATE INDEX IF NOT EXISTS idx_field_checks_conference_checked ON public.field_checks (conference_id, checked_at);

-- ===== 6. contradiction_runs: nightly whole-DB contradiction scan, one row per reason code (and source) =====
CREATE TABLE IF NOT EXISTS public.contradiction_runs (
  id          bigserial PRIMARY KEY,
  run_id      text NOT NULL,
  run_at      timestamptz NOT NULL DEFAULT now(),
  reason_code text NOT NULL,
  source_id   integer,
  count       integer NOT NULL,
  row_ids     integer[]
);
CREATE INDEX IF NOT EXISTS idx_contradiction_runs_run_at ON public.contradiction_runs (run_at);
CREATE INDEX IF NOT EXISTS idx_contradiction_runs_reason_source ON public.contradiction_runs (reason_code, source_id);

-- ===== 7. source_shape_runs: per-source, per-run website shape fingerprint =====
CREATE TABLE IF NOT EXISTS public.source_shape_runs (
  id                bigserial PRIMARY KEY,
  run_id            text NOT NULL,
  run_at            timestamptz NOT NULL DEFAULT now(),
  source_id         integer NOT NULL,
  shells            integer,
  details_parsed    integer,
  details_failed    integer,
  sessions_parsed   integer,
  header_signatures text[],
  fields_filled     jsonb,
  stats             jsonb,
  alarms            text[]
);
CREATE INDEX IF NOT EXISTS idx_source_shape_runs_source_run ON public.source_shape_runs (source_id, run_at);

-- ===== 8. source_health: one row per source per day, red/amber/green + payload (read only via admin_source_health()) =====
CREATE TABLE IF NOT EXISTS public.source_health (
  source_id  integer NOT NULL,
  run_date   date NOT NULL,
  rag        text NOT NULL CHECK (rag IN ('red','amber','green','grey')),
  payload    jsonb NOT NULL,
  updated_at timestamptz DEFAULT now(),
  PRIMARY KEY (source_id, run_date)
);

-- ===== 9. service-role-only access for all five tables (pattern: description_backups / event_page_text) =====
ALTER TABLE public.data_quarantine    ENABLE ROW LEVEL SECURITY;   -- no policy: clients see nothing
ALTER TABLE public.field_checks       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.contradiction_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.source_shape_runs  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.source_health      ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.data_quarantine, public.field_checks, public.contradiction_runs,
                    public.source_shape_runs, public.source_health FROM PUBLIC, anon, authenticated;
REVOKE ALL ON SEQUENCE public.data_quarantine_id_seq, public.field_checks_id_seq, public.contradiction_runs_id_seq,
                       public.source_shape_runs_id_seq FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.data_quarantine, public.field_checks, public.contradiction_runs,
                   public.source_shape_runs, public.source_health TO service_role;
GRANT ALL ON SEQUENCE public.data_quarantine_id_seq, public.field_checks_id_seq, public.contradiction_runs_id_seq,
                      public.source_shape_runs_id_seq TO service_role;

-- ===== 10. admin_source_health(): the owner's health page read path =====
-- Latest source_health row per scraper_sources row (LEFT JOIN: a source with no health row yet shows NULLs).
-- Table output names clash with column names, so every column reference below is qualified.
CREATE OR REPLACE FUNCTION public.admin_source_health()
RETURNS TABLE (source_id integer, source_name text, society text, is_active boolean,
               run_date date, rag text, payload jsonb)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  IF NOT public.is_admin() THEN
    RAISE EXCEPTION 'admin only' USING ERRCODE = 'insufficient_privilege';
  END IF;
  RETURN QUERY
    SELECT s.id, s.source_name, s.society, s.active, h.run_date, h.rag, h.payload
    FROM public.scraper_sources s
    LEFT JOIN LATERAL (
      SELECT sh.run_date, sh.rag, sh.payload
      FROM public.source_health sh
      WHERE sh.source_id = s.id
      ORDER BY sh.run_date DESC
      LIMIT 1
    ) h ON TRUE
    ORDER BY s.id;
END $$;
REVOKE EXECUTE ON FUNCTION public.admin_source_health() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.admin_source_health() TO authenticated;

-- ===== 11. notifications.type: allow 'source_health' (weekly in-app digest to admins) =====
-- Live constraint (read 2026-12-08): notifications_type_check CHECK (type = ANY (ARRAY['reminder','new_in_specialty',
-- 'conference_change','system','contribution_update','moderation'])). Widened by one value; existing rows all satisfy it.
ALTER TABLE public.notifications DROP CONSTRAINT IF EXISTS notifications_type_check;
ALTER TABLE public.notifications ADD CONSTRAINT notifications_type_check
  CHECK (type IN ('reminder','new_in_specialty','conference_change','system','contribution_update','moderation','source_health'));

-- ===== ASSERTS: structure, nothing else changed =====
DO $$
DECLARE b record;
BEGIN
  SELECT * INTO b FROM _db_before;
  IF (SELECT count(*) FROM public.conferences) <> b.n_conf OR (SELECT count(*) FROM public.pricing_tiers) <> b.n_tiers
     OR (SELECT count(*) FROM public.course_sessions) <> b.n_sessions OR (SELECT count(*) FROM public.notifications) <> b.n_notif
     OR (SELECT count(*) FROM public.directory_events) <> b.n_events THEN RAISE EXCEPTION 'a row count changed'; END IF;
  IF (SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='directory_events') <> b.view_cols THEN
    RAISE EXCEPTION 'view columns changed'; END IF;
  IF md5(pg_get_functiondef('public.home_preview()'::regprocedure)) <> b.m_home
     OR md5(pg_get_functiondef('public.event_preview(integer)'::regprocedure)) <> b.m_event
     OR md5(pg_get_functiondef('public.sitemap_events()'::regprocedure)) <> b.m_sitemap THEN
    RAISE EXCEPTION 'anon function definitions changed'; END IF;
  IF (SELECT count(*) FROM pg_attribute WHERE attrelid='public.conferences'::regclass AND attnum>0 AND NOT attisdropped) <> b.conf_cols + 5 THEN
    RAISE EXCEPTION 'conferences should gain exactly 5 columns'; END IF;
  IF (SELECT count(*) FROM pg_attribute WHERE attrelid='public.pricing_tiers'::regclass AND attnum>0 AND NOT attisdropped) <> b.tier_cols + 1 THEN
    RAISE EXCEPTION 'pricing_tiers should gain exactly 1 column'; END IF;
  IF (SELECT count(*) FROM public.conferences WHERE detail_hash IS NOT NULL OR last_detail_attempt_at IS NOT NULL OR last_detail_outcome IS NOT NULL
        OR field_evidence IS NOT NULL OR organiser_name IS NOT NULL) <> 0 THEN RAISE EXCEPTION 'new conference columns were backfilled'; END IF;
  IF (SELECT count(*) FROM public.pricing_tiers WHERE evidence_text IS NOT NULL) <> 0 THEN RAISE EXCEPTION 'evidence_text was backfilled'; END IF;
  -- grants / security mode of the tier RPCs unchanged
  IF (SELECT array_agg(proacl::text ORDER BY proname) FROM pg_proc WHERE proname IN ('remediator_insert_tiers_if_empty','remediator_replace_tiers_if_zero_or_generic')) IS DISTINCT FROM b.acl_rpcs THEN
    RAISE EXCEPTION 'tier RPC grants changed'; END IF;
  IF NOT (SELECT prosecdef FROM pg_proc WHERE oid='public.remediator_replace_tiers_if_zero_or_generic(bigint,jsonb)'::regprocedure)
     OR (SELECT prosecdef FROM pg_proc WHERE oid='public.remediator_insert_tiers_if_empty(integer,jsonb)'::regprocedure) THEN
    RAISE EXCEPTION 'tier RPC security mode changed'; END IF;
  IF (SELECT proconfig::text FROM pg_proc WHERE oid='public.remediator_replace_tiers_if_zero_or_generic(bigint,jsonb)'::regprocedure) NOT LIKE '%search_path=public, pg_catalog%' THEN
    RAISE EXCEPTION 'replace RPC search_path changed'; END IF;
  -- the five tables: RLS on, no policy, no client privilege, service role full
  IF (SELECT count(*) FROM pg_class WHERE relnamespace='public'::regnamespace AND relkind='r' AND relrowsecurity
        AND relname IN ('data_quarantine','field_checks','contradiction_runs','source_shape_runs','source_health')) <> 5 THEN RAISE EXCEPTION 'RLS off on a new table'; END IF;
  IF EXISTS (SELECT 1 FROM pg_policy WHERE polrelid IN ('public.data_quarantine'::regclass,'public.field_checks'::regclass,'public.contradiction_runs'::regclass,
        'public.source_shape_runs'::regclass,'public.source_health'::regclass)) THEN RAISE EXCEPTION 'unexpected policy'; END IF;
  IF (SELECT bool_or(has_table_privilege(r, c.oid, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER'))
        FROM pg_class c CROSS JOIN (VALUES ('anon'),('authenticated')) AS x(r)
        WHERE c.relnamespace='public'::regnamespace AND c.relname IN ('data_quarantine','field_checks','contradiction_runs','source_shape_runs','source_health')) THEN
    RAISE EXCEPTION 'anon/authenticated privilege on a new table'; END IF;
  IF (SELECT bool_or(has_sequence_privilege(r, c.oid, 'USAGE,SELECT,UPDATE'))
        FROM pg_class c CROSS JOIN (VALUES ('anon'),('authenticated')) AS x(r)
        WHERE c.relnamespace='public'::regnamespace AND c.relname IN ('data_quarantine_id_seq','field_checks_id_seq','contradiction_runs_id_seq','source_shape_runs_id_seq')) THEN
    RAISE EXCEPTION 'anon/authenticated privilege on a new sequence'; END IF;
  IF NOT (SELECT bool_and(has_table_privilege('service_role', c.oid, 'SELECT') AND has_table_privilege('service_role', c.oid, 'INSERT')
                          AND has_table_privilege('service_role', c.oid, 'UPDATE') AND has_table_privilege('service_role', c.oid, 'DELETE'))
        FROM pg_class c WHERE c.relnamespace='public'::regnamespace AND c.relname IN ('data_quarantine','field_checks','contradiction_runs','source_shape_runs','source_health')) THEN
    RAISE EXCEPTION 'service_role lacks privilege'; END IF;
  -- admin function grants
  IF NOT has_function_privilege('authenticated','public.admin_source_health()','EXECUTE')
     OR has_function_privilege('anon','public.admin_source_health()','EXECUTE')
     OR has_function_privilege('public','public.admin_source_health()','EXECUTE') THEN RAISE EXCEPTION 'admin_source_health grants wrong'; END IF;
  RAISE NOTICE 'structure asserts passed';
END $$;

-- ===== ASSERTS: constraints on the new columns / tables =====
DO $$
DECLARE b record; cid integer; caught boolean;
BEGIN
  SELECT * INTO b FROM _db_before; cid := b.cid_notiers;
  IF cid IS NULL THEN RAISE EXCEPTION 'dry run needs a conference without tiers'; END IF;
  -- last_detail_outcome vocabulary
  UPDATE public.conferences SET last_detail_outcome = 'ok', detail_hash = 'h', last_detail_attempt_at = now(), organiser_name = 'Org',
         field_evidence = '{"venue":{"text":"x","url":"https://e.org","identity":"own_page","method":"extractor","at":"2026-12-08"}}'::jsonb WHERE id = cid;
  UPDATE public.conferences SET last_detail_outcome = 'blocked' WHERE id = cid;
  UPDATE public.conferences SET last_detail_outcome = 'error_page' WHERE id = cid;
  UPDATE public.conferences SET last_detail_outcome = 'failed' WHERE id = cid;
  UPDATE public.conferences SET last_detail_outcome = NULL WHERE id = cid;
  caught := FALSE;
  BEGIN UPDATE public.conferences SET last_detail_outcome = 'bogus' WHERE id = cid; EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'last_detail_outcome CHECK not enforced'; END IF;
  -- evidence_text <= 400
  INSERT INTO public.pricing_tiers (conference_id, tier_label, price_gbp, evidence_text) VALUES (cid, 'ok400', 1, repeat('a', 400));
  caught := FALSE;
  BEGIN INSERT INTO public.pricing_tiers (conference_id, tier_label, price_gbp, evidence_text) VALUES (cid, 'x401', 1, repeat('a', 401));
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'evidence_text length CHECK not enforced'; END IF;
  DELETE FROM public.pricing_tiers WHERE conference_id = cid;
  -- new-table CHECKs and NOT NULLs
  caught := FALSE;
  BEGIN INSERT INTO public.data_quarantine (run_id, table_name, reason_code) VALUES ('r', 'user_profiles', 'x'); EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'data_quarantine.table_name CHECK not enforced'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.field_checks (run_id, field, verdict) VALUES ('r', 'venue', 'maybe'); EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'field_checks.verdict CHECK not enforced'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.source_health (source_id, run_date, rag, payload) VALUES (1, current_date, 'purple', '{}'); EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'source_health.rag CHECK not enforced'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.data_quarantine (table_name, reason_code) VALUES ('conferences', 'x'); EXCEPTION WHEN not_null_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'data_quarantine.run_id NOT NULL not enforced'; END IF;
  RAISE NOTICE 'constraint asserts passed';
END $$;

-- ===== ASSERTS: service role can write every new table; anon / authenticated cannot read or write =====
DO $$
DECLARE who text; t text; caught boolean; n integer; q record;
BEGIN
  SET LOCAL ROLE service_role;
  INSERT INTO public.data_quarantine (run_id, source_id, table_name, row_id, conference_id, field, old_value, new_value, reason_code, writer)
    VALUES ('dry', 14, 'pricing_tiers', '1', 1, 'tier', '{"label":"a"}'::jsonb, NULL, 'deny_list', 'dry_run') RETURNING * INTO q;
  INSERT INTO public.data_quarantine (run_id, source_id, table_name, row_id, conference_id, field, old_value, reason_code, writer)
    VALUES ('dry', 14, 'course_sessions', '3f2b8c1e-9d4a-4c6e-8a51-0b7d2e9f4a10', 1, NULL, '{"start_date":"2027-01-01"}'::jsonb, 'replaced', 'dry_run');
  IF q.expires_at < now() + interval '29 days' OR q.expires_at > now() + interval '31 days' OR q.removed_at IS NULL OR q.restored_at IS NOT NULL THEN
    RAISE EXCEPTION 'data_quarantine defaults wrong'; END IF;
  INSERT INTO public.field_checks (run_id, conference_id, source_id, field, verdict, stored_value, page_value, detail, method)
    VALUES ('dry', 1, 14, 'venue_name', 'mismatch', 'a', 'b', 'd', 'rule');
  INSERT INTO public.field_checks (run_id, field, verdict) VALUES ('dry', 'city', 'match'), ('dry', 'city', 'unverifiable');
  INSERT INTO public.contradiction_runs (run_id, reason_code, source_id, count, row_ids) VALUES ('dry', 'past_date_live', 14, 2, ARRAY[1,2]);
  INSERT INTO public.source_shape_runs (run_id, source_id, shells, details_parsed, details_failed, sessions_parsed, header_signatures, fields_filled, stats, alarms)
    VALUES ('dry', 14, 10, 9, 1, 0, ARRAY['a|b'], '{"venue":9}'::jsonb, '{}'::jsonb, ARRAY['shells_drop']);
  INSERT INTO public.source_health (source_id, run_date, rag, payload) VALUES (14, current_date, 'red', '{"k":1}'::jsonb);
  UPDATE public.source_health SET rag = 'amber' WHERE source_id = 14 AND run_date = current_date;
  SELECT count(*) INTO n FROM public.data_quarantine WHERE run_id = 'dry';
  RESET ROLE;
  IF n <> 2 THEN RAISE EXCEPTION 'service_role insert/select failed (%)', n; END IF;
  IF NOT EXISTS (SELECT 1 FROM public.data_quarantine WHERE run_id='dry' AND table_name='course_sessions' AND row_id = '3f2b8c1e-9d4a-4c6e-8a51-0b7d2e9f4a10') THEN RAISE EXCEPTION 'data_quarantine.row_id does not hold a session uuid'; END IF;
  IF (SELECT count(DISTINCT id) FROM public.field_checks WHERE run_id='dry') <> 3 THEN RAISE EXCEPTION 'field_checks ids'; END IF;
  IF (SELECT checked_at FROM public.field_checks WHERE run_id='dry' AND field='venue_name') IS NULL THEN RAISE EXCEPTION 'field_checks.checked_at default missing'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.source_health (source_id, run_date, rag, payload) VALUES (14, current_date, 'green', '{}'); EXCEPTION WHEN unique_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'source_health PK not enforced'; END IF;

  FOREACH who IN ARRAY ARRAY['anon', 'authenticated'] LOOP
    FOREACH t IN ARRAY ARRAY['data_quarantine','field_checks','contradiction_runs','source_shape_runs','source_health'] LOOP
      caught := FALSE;
      EXECUTE format('SET LOCAL ROLE %I', who);
      BEGIN EXECUTE format('SELECT count(*) FROM public.%I', t); EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
      RESET ROLE;
      IF NOT caught THEN RAISE EXCEPTION '% could SELECT %', who, t; END IF;
      caught := FALSE;
      EXECUTE format('SET LOCAL ROLE %I', who);
      BEGIN EXECUTE format('DELETE FROM public.%I', t); EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
      RESET ROLE;
      IF NOT caught THEN RAISE EXCEPTION '% could DELETE %', who, t; END IF;
    END LOOP;
    caught := FALSE;
    EXECUTE format('SET LOCAL ROLE %I', who);
    BEGIN INSERT INTO public.source_health (source_id, run_date, rag, payload) VALUES (99999, current_date, 'red', '{}'); EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
    RESET ROLE;
    IF NOT caught THEN RAISE EXCEPTION '% could INSERT source_health', who; END IF;
  END LOOP;
  RAISE NOTICE 'access asserts passed';
END $$;

-- ===== ASSERTS: tier RPCs keep their provenance rule and now store evidence_text =====
DO $$
DECLARE b record; cid integer; msg text; n integer; r record; long400 text := repeat('é', 450); who text;
BEGIN
  SELECT * INTO b FROM _db_before; cid := b.cid_notiers;
  -- insert_if_empty: a tier without provenance is still rejected, nothing written (no identity / blank url / legacy identity)
  FOREACH msg IN ARRAY ARRAY['{"tier_label":"NoProv","price_gbp":"10","currency":"GBP"}',
                             '{"tier_label":"NoUrl","price_gbp":"10","currency":"GBP","evidence_identity":"own_page","evidence_url":""}',
                             '{"tier_label":"Legacy","price_gbp":"10","currency":"GBP","evidence_identity":"legacy","evidence_url":"https://e.org"}'] LOOP
    BEGIN
      PERFORM public.remediator_insert_tiers_if_empty(cid, jsonb_build_array(msg::jsonb));
      RAISE EXCEPTION 'insert RPC accepted a tier without provenance: %', msg;
    EXCEPTION WHEN raise_exception THEN
      IF SQLERRM NOT LIKE 'provenance_rejected:%' THEN RAISE EXCEPTION 'unexpected error: %', SQLERRM; END IF;
    END;
  END LOOP;
  IF EXISTS (SELECT 1 FROM public.pricing_tiers WHERE conference_id = cid) THEN RAISE EXCEPTION 'rejected tiers were written'; END IF;
  -- a mixed list (one good, one without provenance) writes nothing
  BEGIN
    PERFORM public.remediator_insert_tiers_if_empty(cid,
      '[{"tier_label":"A","price_gbp":"10","currency":"EUR","evidence_identity":"own_page","evidence_url":"https://e.org/p","evidence_text":"Delegate EUR 10"},{"tier_label":"B","price_gbp":"11"}]'::jsonb);
    RAISE EXCEPTION 'mixed list accepted';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM NOT LIKE 'provenance_rejected:%' THEN RAISE EXCEPTION 'unexpected error: %', SQLERRM; END IF;
  END;
  IF EXISTS (SELECT 1 FROM public.pricing_tiers WHERE conference_id = cid) THEN RAISE EXCEPTION 'mixed list wrote tiers'; END IF;
  -- accepted tiers: evidence_text stored (cut at 400; blank / absent -> NULL)
  n := public.remediator_insert_tiers_if_empty(cid,
      jsonb_build_array(
        '{"tier_label":"A","price_gbp":"10","currency":"EUR","evidence_identity":"own_page","evidence_url":"https://e.org/p","evidence_text":"Delegate EUR 10","written_by":"dry"}'::jsonb,
        jsonb_build_object('tier_label','Long','price_gbp','12','currency','GBP','evidence_identity','strong','evidence_url','https://e.org/q','evidence_text', long400),
        '{"tier_label":"Blank","price_gbp":"13","currency":"GBP","evidence_identity":"strong","evidence_url":"https://e.org/q","evidence_text":""}'::jsonb,
        '{"tier_label":"Absent","price_gbp":"14","currency":"GBP","evidence_identity":"strong","evidence_url":"https://e.org/q"}'::jsonb));
  IF n <> 4 THEN RAISE EXCEPTION 'insert RPC wrote % rows', n; END IF;
  SELECT * INTO r FROM public.pricing_tiers WHERE conference_id = cid AND tier_label = 'A';
  IF r.evidence_text IS DISTINCT FROM 'Delegate EUR 10' OR r.evidence_url <> 'https://e.org/p' OR r.evidence_identity <> 'own_page' OR r.written_by <> 'dry' OR r.currency <> 'EUR' THEN
    RAISE EXCEPTION 'insert RPC did not store provenance + evidence_text'; END IF;
  IF (SELECT char_length(evidence_text) FROM public.pricing_tiers WHERE conference_id = cid AND tier_label = 'Long') <> 400 THEN RAISE EXCEPTION 'long evidence_text not cut to 400'; END IF;
  IF EXISTS (SELECT 1 FROM public.pricing_tiers WHERE conference_id = cid AND tier_label IN ('Blank','Absent') AND evidence_text IS NOT NULL) THEN
    RAISE EXCEPTION 'blank / absent evidence_text should be NULL'; END IF;
  -- tiers exist -> returns 0 (unchanged behaviour)
  IF public.remediator_insert_tiers_if_empty(cid, '[{"tier_label":"Z","price_gbp":"1","currency":"GBP","evidence_identity":"own_page","evidence_url":"https://e.org/p"}]'::jsonb) <> 0 THEN
    RAISE EXCEPTION 'insert RPC wrote into a non-empty conference'; END IF;

  -- replace_if_zero_or_generic on a false-Free conference
  DELETE FROM public.pricing_tiers WHERE conference_id = cid;
  INSERT INTO public.pricing_tiers (conference_id, tier_label, price_gbp, currency) VALUES (cid, 'Free', 0, 'GBP');
  BEGIN
    PERFORM public.remediator_replace_tiers_if_zero_or_generic(cid, '[{"tier_label":"Delegate","price_gbp":"100","currency":"GBP"}]'::jsonb);
    RAISE EXCEPTION 'replace RPC accepted a tier without provenance';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM NOT LIKE 'provenance_rejected:%' THEN RAISE EXCEPTION 'unexpected error: %', SQLERRM; END IF;
  END;
  IF (SELECT count(*) FROM public.pricing_tiers WHERE conference_id = cid AND tier_label = 'Free') <> 1 THEN RAISE EXCEPTION 'replace RPC touched tiers on rejection'; END IF;
  n := public.remediator_replace_tiers_if_zero_or_generic(cid, jsonb_build_array(
        '{"tier_label":"Delegate","price_gbp":"100","currency":"GBP","early_bird_deadline":"2027-01-31","is_early_bird":true,"evidence_identity":"own_page","evidence_url":"https://e.org/p","evidence_text":"Delegate £100 (early bird to 31 Jan)","written_by":"dry"}'::jsonb,
        jsonb_build_object('tier_label','Long','price_gbp','120','currency','GBP','evidence_identity','strong','evidence_url','https://e.org/q','evidence_text', long400),
        '{"tier_label":"NoText","price_gbp":"130","currency":"GBP","evidence_identity":"strong","evidence_url":"https://e.org/q"}'::jsonb));
  IF n <> 3 THEN RAISE EXCEPTION 'replace RPC wrote % rows', n; END IF;
  SELECT * INTO r FROM public.pricing_tiers WHERE conference_id = cid AND tier_label = 'Delegate';
  IF r.evidence_text IS DISTINCT FROM 'Delegate £100 (early bird to 31 Jan)' OR r.is_early_bird IS NOT TRUE OR r.early_bird_deadline <> DATE '2027-01-31'
     OR r.evidence_identity <> 'own_page' OR r.written_by <> 'dry' THEN RAISE EXCEPTION 'replace RPC did not store evidence_text + provenance'; END IF;
  IF (SELECT char_length(evidence_text) FROM public.pricing_tiers WHERE conference_id = cid AND tier_label = 'Long') <> 400 THEN RAISE EXCEPTION 'replace: long evidence_text not cut'; END IF;
  IF (SELECT evidence_text FROM public.pricing_tiers WHERE conference_id = cid AND tier_label = 'NoText') IS NOT NULL THEN RAISE EXCEPTION 'replace: absent evidence_text not NULL'; END IF;
  IF EXISTS (SELECT 1 FROM public.pricing_tiers WHERE conference_id = cid AND tier_label = 'Free') THEN RAISE EXCEPTION 'replace RPC left the false-Free tier'; END IF;
  -- real tiers now -> a second replace returns 0
  IF public.remediator_replace_tiers_if_zero_or_generic(cid, '[{"tier_label":"Q","price_gbp":"5","currency":"GBP","evidence_identity":"own_page","evidence_url":"https://e.org/p"}]'::jsonb) <> 0 THEN
    RAISE EXCEPTION 'replace RPC replaced real tiers'; END IF;

  -- who can call the RPCs: service_role yes, anon / authenticated no
  DELETE FROM public.pricing_tiers WHERE conference_id = cid;
  SET LOCAL ROLE service_role;
  n := public.remediator_insert_tiers_if_empty(cid, '[{"tier_label":"S","price_gbp":"1","currency":"GBP","evidence_identity":"own_page","evidence_url":"https://e.org/p","evidence_text":"S 1"}]'::jsonb);
  RESET ROLE;
  IF n <> 1 THEN RAISE EXCEPTION 'service_role insert RPC failed'; END IF;
  FOREACH who IN ARRAY ARRAY['anon', 'authenticated'] LOOP
    EXECUTE format('SET LOCAL ROLE %I', who);
    BEGIN
      PERFORM public.remediator_insert_tiers_if_empty(cid, '[]'::jsonb);
      RESET ROLE; RAISE EXCEPTION '% could call the insert RPC', who;
    EXCEPTION WHEN insufficient_privilege THEN RESET ROLE; END;
    EXECUTE format('SET LOCAL ROLE %I', who);
    BEGIN
      PERFORM public.remediator_replace_tiers_if_zero_or_generic(cid, '[]'::jsonb);
      RESET ROLE; RAISE EXCEPTION '% could call the replace RPC', who;
    EXCEPTION WHEN insufficient_privilege THEN RESET ROLE; END;
  END LOOP;
  DELETE FROM public.pricing_tiers WHERE conference_id = cid;
  RAISE NOTICE 'RPC asserts passed';
END $$;

-- ===== ASSERTS: admin_source_health() =====
DO $$
DECLARE b record; msg text; n integer; r record; n_null integer;
BEGIN
  SELECT * INTO b FROM _db_before;
  -- no JWT (postgres session): not an admin -> the function itself raises insufficient_privilege
  BEGIN
    PERFORM * FROM public.admin_source_health();
    RAISE EXCEPTION 'admin_source_health ran for a non-admin (no jwt)';
  EXCEPTION WHEN insufficient_privilege THEN IF SQLERRM <> 'admin only' THEN RAISE EXCEPTION 'unexpected message: %', SQLERRM; END IF; END;
  -- as authenticated with no claims
  SET LOCAL ROLE authenticated;
  BEGIN
    PERFORM * FROM public.admin_source_health();
    RESET ROLE; RAISE EXCEPTION 'authenticated (no claims) could call it';
  EXCEPTION WHEN insufficient_privilege THEN
    msg := SQLERRM; RESET ROLE;
    IF msg <> 'admin only' THEN RAISE EXCEPTION 'authenticated: expected the function refusal, got %', msg; END IF;
  END;
  -- as anon: no EXECUTE at all
  SET LOCAL ROLE anon;
  BEGIN
    PERFORM * FROM public.admin_source_health();
    RESET ROLE; RAISE EXCEPTION 'anon could call it';
  EXCEPTION WHEN insufficient_privilege THEN
    msg := SQLERRM; RESET ROLE;
    IF msg NOT LIKE 'permission denied%' THEN RAISE EXCEPTION 'anon: expected a grant refusal, got %', msg; END IF;
  END;
  -- signed in as an existing NON-admin profile
  IF b.plain_id IS NOT NULL THEN
    PERFORM set_config('request.jwt.claims', json_build_object('sub', b.plain_id, 'role', 'authenticated')::text, true);
    PERFORM set_config('request.jwt.claim.sub', b.plain_id::text, true);
    SET LOCAL ROLE authenticated;
    BEGIN
      PERFORM * FROM public.admin_source_health();
      RESET ROLE; RAISE EXCEPTION 'a non-admin user could call it';
    EXCEPTION WHEN insufficient_privilege THEN RESET ROLE; END;
  END IF;
  -- signed in as an existing ADMIN profile (no user data is written)
  IF b.admin_id IS NULL THEN
    RAISE NOTICE 'no admin profile exists: admin positive path skipped';
  ELSE
    -- two health rows for source 14, one for source 15: the latest per source wins; the others show NULLs
    DELETE FROM public.source_health;   -- drop the rows the access block wrote
    INSERT INTO public.source_health (source_id, run_date, rag, payload) VALUES
      (14, current_date - 3, 'green', '{"v":"old"}'), (14, current_date - 1, 'red', '{"v":"new"}'), (15, current_date - 2, 'grey', '{}');
    PERFORM set_config('request.jwt.claims', json_build_object('sub', b.admin_id, 'role', 'authenticated')::text, true);
    PERFORM set_config('request.jwt.claim.sub', b.admin_id::text, true);
    SET LOCAL ROLE authenticated;
    SELECT count(*) INTO n FROM public.admin_source_health();
    SELECT * INTO r FROM public.admin_source_health() WHERE source_id = 14;
    SELECT count(*) INTO n_null FROM public.admin_source_health() WHERE rag IS NULL;
    RESET ROLE;
    IF n <> b.n_sources THEN RAISE EXCEPTION 'admin_source_health returned % rows, expected % (one per source)', n, b.n_sources; END IF;
    IF r.rag <> 'red' OR r.payload ->> 'v' <> 'new' OR r.run_date <> current_date - 1 THEN RAISE EXCEPTION 'latest health row not chosen: %', r; END IF;
    IF r.source_name IS NULL THEN RAISE EXCEPTION 'source_name missing'; END IF;
    IF n_null <> b.n_sources - 2 THEN RAISE EXCEPTION 'sources without health must show NULLs (got % of %)', n_null, b.n_sources - 2; END IF;
  END IF;
  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  RAISE NOTICE 'admin_source_health asserts passed';
END $$;

-- ===== ASSERTS: notifications.type accepts source_health, still rejects unknown values =====
DO $$
DECLARE uid uuid; caught boolean;
BEGIN
  SELECT id INTO uid FROM auth.users LIMIT 1;
  IF uid IS NULL THEN RAISE NOTICE 'no users: notifications insert skipped'; RETURN; END IF;
  INSERT INTO public.notifications (user_id, type, title) VALUES (uid, 'source_health', '3 sources red');
  INSERT INTO public.notifications (user_id, type, title) VALUES (uid, 'moderation', 'old value still ok');
  caught := FALSE;
  BEGIN INSERT INTO public.notifications (user_id, type, title) VALUES (uid, 'bogus', 'x'); EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'notifications.type CHECK no longer rejects unknown values'; END IF;
  DELETE FROM public.notifications WHERE user_id = uid AND type = 'moderation' AND title = 'old value still ok';   -- keep the 'source_health' row: the rollback script must remove it
  RAISE NOTICE 'notifications asserts passed';
END $$;

-- ===== ROLLBACK SCRIPT works and restores the live state =====
-- Rollback of 20261208000000_data_accuracy.sql (Brief F database layer).
-- Restores both tier RPCs to their live bodies (read from production 2026-12-08, identical to 20261031000000), drops the five
-- measurement tables (their contents are derived data; data_quarantine rows are the only copy of removed values, so restore
-- anything you still need with tools/restore_quarantine.py BEFORE running this), drops the added columns and function, and
-- narrows notifications.type back. Rows of type 'source_health' cannot survive the narrower CHECK: they are deleted first.
SET LOCAL lock_timeout = '10s';

-- notifications.type back to the six original values
DELETE FROM public.notifications WHERE type = 'source_health';
ALTER TABLE public.notifications DROP CONSTRAINT IF EXISTS notifications_type_check;
ALTER TABLE public.notifications ADD CONSTRAINT notifications_type_check
  CHECK (type IN ('reminder','new_in_specialty','conference_change','system','contribution_update','moderation'));

DROP FUNCTION IF EXISTS public.admin_source_health();
DROP TABLE IF EXISTS public.source_health;
DROP TABLE IF EXISTS public.source_shape_runs;
DROP TABLE IF EXISTS public.contradiction_runs;
DROP TABLE IF EXISTS public.field_checks;
DROP TABLE IF EXISTS public.data_quarantine;

-- tier RPCs back to the bodies without evidence_text (the function must go first: it writes the column dropped below)
CREATE OR REPLACE FUNCTION public.remediator_insert_tiers_if_empty(p_conference_id INTEGER, p_tiers JSONB)
RETURNS INTEGER LANGUAGE plpgsql SET search_path = public AS $$
DECLARE
  t JSONB;
  n INTEGER := 0;
BEGIN
  -- Provenance gate (2026-10-31): every tier must carry evidence_identity own_page|strong AND a non-empty evidence_url.
  FOR t IN SELECT * FROM jsonb_array_elements(COALESCE(p_tiers, '[]'::jsonb)) LOOP
    IF COALESCE(t ->> 'evidence_identity', '') NOT IN ('own_page', 'strong')
       OR NULLIF(t ->> 'evidence_url', '') IS NULL THEN
      RAISE EXCEPTION 'provenance_rejected: %', COALESCE(t ->> 'tier_label', '');
    END IF;
  END LOOP;
  PERFORM 1 FROM conferences WHERE id = p_conference_id FOR UPDATE;
  IF NOT FOUND THEN
    RETURN 0;
  END IF;
  IF EXISTS (SELECT 1 FROM pricing_tiers WHERE conference_id = p_conference_id) THEN
    RETURN 0;
  END IF;
  FOR t IN SELECT * FROM jsonb_array_elements(COALESCE(p_tiers, '[]'::jsonb)) LOOP
    IF NULLIF(t ->> 'tier_label', '') IS NULL OR NULLIF(t ->> 'price_gbp', '') IS NULL THEN
      CONTINUE;
    END IF;
    INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency, is_early_bird, early_bird_deadline,
                               evidence_url, evidence_identity, written_by)
    VALUES (p_conference_id, t ->> 'tier_label', (t ->> 'price_gbp')::numeric,
            COALESCE(NULLIF(t ->> 'currency', ''), 'GBP'),
            COALESCE((t ->> 'is_early_bird')::boolean, FALSE),
            NULLIF(t ->> 'early_bird_deadline', '')::date,
            NULLIF(t ->> 'evidence_url', ''), t ->> 'evidence_identity', NULLIF(t ->> 'written_by', ''));
    n := n + 1;
  END LOOP;
  RETURN n;
END $$;
REVOKE EXECUTE ON FUNCTION public.remediator_insert_tiers_if_empty(INTEGER, JSONB) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.remediator_insert_tiers_if_empty(INTEGER, JSONB) TO service_role;

CREATE OR REPLACE FUNCTION public.remediator_replace_tiers_if_zero_or_generic(p_conference_id bigint, p_tiers jsonb)
RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_catalog AS $$
DECLARE
  t jsonb;
  v jsonb := '[]'::jsonb;
  n_exist integer;
  n_zero integer;
  one_label text;
  price numeric;
  cur text;
  dl date;
  any_pos boolean := FALSE;
  n integer := 0;
BEGIN
  -- Provenance gate (2026-10-31): every tier must carry evidence_identity own_page|strong AND a non-empty evidence_url.
  FOR t IN SELECT * FROM jsonb_array_elements(COALESCE(p_tiers, '[]'::jsonb)) LOOP
    IF COALESCE(t ->> 'evidence_identity', '') NOT IN ('own_page', 'strong')
       OR NULLIF(t ->> 'evidence_url', '') IS NULL THEN
      RAISE EXCEPTION 'provenance_rejected: %', COALESCE(t ->> 'tier_label', '');
    END IF;
  END LOOP;

  PERFORM 1 FROM conferences WHERE id = p_conference_id FOR UPDATE;
  IF NOT FOUND THEN RETURN 0; END IF;

  SELECT count(*), count(*) FILTER (WHERE price_gbp = 0), min(tier_label)
    INTO n_exist, n_zero, one_label
    FROM pricing_tiers WHERE conference_id = p_conference_id;
  IF n_exist = 0 THEN RETURN 0; END IF;
  IF NOT (n_zero = n_exist
          OR (n_exist = 1 AND lower(regexp_replace(btrim(one_label), '\s+', ' ', 'g'))
              IN ('standard','registration','registration fee','fee','fees','price','course fee','delegate'))) THEN
    RETURN 0;
  END IF;

  FOR t IN SELECT * FROM jsonb_array_elements(COALESCE(p_tiers, '[]'::jsonb)) LOOP
    BEGIN
      IF NULLIF(btrim(t ->> 'tier_label'), '') IS NULL THEN CONTINUE; END IF;
      IF COALESCE(t ->> 'price_gbp', '') !~ '^\d{1,8}(\.\d{1,2})?$' THEN CONTINUE; END IF;
      cur := upper(btrim(COALESCE(t ->> 'currency', '')));
      IF cur !~ '^[A-Z]{3}$' THEN CONTINUE; END IF;   -- no GBP default, ever
      price := (t ->> 'price_gbp')::numeric;
      dl := NULL;
      IF COALESCE(t ->> 'early_bird_deadline', '') ~ '^\d{4}-\d{2}-\d{2}$' THEN
        BEGIN
          dl := (t ->> 'early_bird_deadline')::date;
        EXCEPTION WHEN others THEN
          dl := NULL;   -- an impossible date (2027-02-31) drops the deadline, never the tier
        END;
      END IF;
      IF price > 0 THEN any_pos := TRUE; END IF;
      v := v || jsonb_build_array(jsonb_build_object(
             'l', btrim(t ->> 'tier_label'), 'p', price, 'c', cur,
             'e', COALESCE((t ->> 'is_early_bird')::boolean, FALSE), 'd', dl,
             'u', NULLIF(t ->> 'evidence_url', ''), 'i', t ->> 'evidence_identity',
             'w', NULLIF(t ->> 'written_by', '')));
    EXCEPTION WHEN others THEN
      CONTINUE;   -- bad boolean: skip this tier only (a bad date only nulls the deadline)
    END;
  END LOOP;
  IF NOT any_pos THEN RETURN 0; END IF;

  DELETE FROM pricing_tiers WHERE conference_id = p_conference_id;
  FOR t IN SELECT * FROM jsonb_array_elements(v) LOOP
    INSERT INTO pricing_tiers (conference_id, tier_label, price_gbp, currency, is_early_bird, early_bird_deadline,
                               evidence_url, evidence_identity, written_by)
    VALUES (p_conference_id, t ->> 'l', (t ->> 'p')::numeric, t ->> 'c', (t ->> 'e')::boolean,
            NULLIF(t ->> 'd', 'null')::date, t ->> 'u', t ->> 'i', t ->> 'w');
    n := n + 1;
  END LOOP;
  RETURN n;
END $$;
REVOKE EXECUTE ON FUNCTION public.remediator_replace_tiers_if_zero_or_generic(bigint, jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.remediator_replace_tiers_if_zero_or_generic(bigint, jsonb) TO service_role;

ALTER TABLE public.pricing_tiers DROP CONSTRAINT IF EXISTS pricing_tiers_evidence_text_check;
ALTER TABLE public.pricing_tiers DROP COLUMN IF EXISTS evidence_text;

ALTER TABLE public.conferences DROP CONSTRAINT IF EXISTS conferences_last_detail_outcome_check;
ALTER TABLE public.conferences
  DROP COLUMN IF EXISTS detail_hash,
  DROP COLUMN IF EXISTS last_detail_attempt_at,
  DROP COLUMN IF EXISTS last_detail_outcome,
  DROP COLUMN IF EXISTS field_evidence,
  DROP COLUMN IF EXISTS organiser_name;

DO $$
DECLARE b record;
BEGIN
  SELECT * INTO b FROM _db_before;
  IF to_regclass('public.data_quarantine') IS NOT NULL OR to_regclass('public.field_checks') IS NOT NULL OR to_regclass('public.contradiction_runs') IS NOT NULL
     OR to_regclass('public.source_shape_runs') IS NOT NULL OR to_regclass('public.source_health') IS NOT NULL THEN RAISE EXCEPTION 'rollback left a table'; END IF;
  IF to_regprocedure('public.admin_source_health()') IS NOT NULL THEN RAISE EXCEPTION 'rollback left admin_source_health'; END IF;
  IF (SELECT count(*) FROM pg_attribute WHERE attrelid='public.conferences'::regclass AND attnum>0 AND NOT attisdropped) <> b.conf_cols THEN RAISE EXCEPTION 'conferences columns not restored'; END IF;
  IF (SELECT count(*) FROM pg_attribute WHERE attrelid='public.pricing_tiers'::regclass AND attnum>0 AND NOT attisdropped) <> b.tier_cols THEN RAISE EXCEPTION 'pricing_tiers columns not restored'; END IF;
  IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname IN ('conferences_last_detail_outcome_check','pricing_tiers_evidence_text_check')) THEN RAISE EXCEPTION 'rollback left a constraint'; END IF;
  IF md5(pg_get_functiondef('public.remediator_insert_tiers_if_empty(integer,jsonb)'::regprocedure)) <> b.m_ins
     OR md5(pg_get_functiondef('public.remediator_replace_tiers_if_zero_or_generic(bigint,jsonb)'::regprocedure)) <> b.m_rep THEN
    RAISE EXCEPTION 'tier RPC bodies not restored byte-for-byte'; END IF;
  IF (SELECT array_agg(proacl::text ORDER BY proname) FROM pg_proc WHERE proname IN ('remediator_insert_tiers_if_empty','remediator_replace_tiers_if_zero_or_generic')) IS DISTINCT FROM b.acl_rpcs THEN
    RAISE EXCEPTION 'tier RPC grants not restored'; END IF;
  IF (SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname='notifications_type_check' AND conrelid='public.notifications'::regclass) IS DISTINCT FROM b.c_notif THEN
    RAISE EXCEPTION 'notifications_type_check not restored'; END IF;
  IF EXISTS (SELECT 1 FROM public.notifications WHERE type = 'source_health') THEN RAISE EXCEPTION 'source_health notifications survived rollback'; END IF;
  IF (SELECT count(*) FROM public.notifications) <> b.n_notif OR (SELECT count(*) FROM public.conferences) <> b.n_conf OR (SELECT count(*) FROM public.pricing_tiers) <> b.n_tiers THEN
    RAISE EXCEPTION 'rollback changed row counts'; END IF;
  RAISE NOTICE 'rollback asserts passed';
END $$;

ROLLBACK;

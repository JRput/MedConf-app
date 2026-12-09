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

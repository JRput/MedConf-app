-- 20261210000000: Brief F (data accuracy) — persistent "kept unconfirmed" flags, ticket OR-TD (owner review 2026-12-10, Q6/Q8).
-- When the data contract keeps a stored value it could not confirm (stored_tiers_kept_unconfirmed / stored_value_kept_unconfirmed)
-- the writer (database.py, ticket OR-TA) records it here and deletes the row when a later read confirms the value. The nightly
-- source_health_report counts rows flagged for 7+ days (health page + admin notice). Nothing else changes.
--   * new service-only table contract_flags: RLS on, NO policy, no grant to PUBLIC/anon/authenticated
-- Additive, no backfill. Idempotent to re-apply. No BEGIN/COMMIT (the applier wraps it in one transaction).
SET LOCAL lock_timeout = '10s';

CREATE TABLE IF NOT EXISTS public.contract_flags (
  conference_id   integer NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  field           text NOT NULL,                       -- 'pricing_tiers' for prices (database.PRICING_FLAG_FIELD), else the conference column name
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

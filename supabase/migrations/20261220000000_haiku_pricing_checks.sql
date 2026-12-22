-- 20261220000000: Haiku pricing step (Rai, 19-20 Dec 2026) - the "already checked" record. NOT APPLIED: go-live step only,
-- after Rai's OK. The weekly Haiku run (medconf-scraper/extractors/haiku_pricing.py) writes one row per event it checked:
-- the nightly page hash it saw (conferences.detail_hash) and its answer. Next Sunday the event is left out while that hash is
-- unchanged (re-checked after 8 weeks, or when an admin flags it again), so Haiku is never paid twice for the same page.
--   * new service-only table haiku_pricing_checks: RLS on, NO policy, no grant to PUBLIC/anon/authenticated
-- Additive, no backfill. Idempotent to re-apply. No BEGIN/COMMIT (the applier wraps it in one transaction).
SET LOCAL lock_timeout = '10s';

CREATE TABLE IF NOT EXISTS public.haiku_pricing_checks (
  conference_id integer PRIMARY KEY REFERENCES public.conferences(id) ON DELETE CASCADE,
  source_id     integer NOT NULL,
  checked_on    date NOT NULL,
  page_hash     text,                  -- conferences.detail_hash when Haiku checked (NULL = unknown: re-checked after 8 weeks)
  decision      text NOT NULL,         -- the save gate's decision: would_save / same / nothing / keep_flag / ...
  haiku_status  text,                  -- Haiku's own answer: prices / none_published / could_not_open
  usd           numeric(10,5),
  run_id        text,
  updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_haiku_pricing_checks_source ON public.haiku_pricing_checks (source_id);

ALTER TABLE public.haiku_pricing_checks ENABLE ROW LEVEL SECURITY;   -- no policy: clients see nothing
REVOKE ALL ON TABLE public.haiku_pricing_checks FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.haiku_pricing_checks TO service_role;

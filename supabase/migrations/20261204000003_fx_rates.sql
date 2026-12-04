-- UX Brief A §5: currency conversion table for price bands. Idempotent.
-- Written weekly by medconf-scraper/fetch_fx_rates.py (service role). Read by signed-in users only.
CREATE TABLE IF NOT EXISTS public.fx_rates (
  currency     text PRIMARY KEY CHECK (currency ~ '^[A-Z]{3}$'),
  rate_to_gbp  numeric(18,8) NOT NULL CHECK (rate_to_gbp > 0),   -- GBP per 1 unit of `currency`
  fetched_at   timestamptz NOT NULL DEFAULT now(),
  source       text NOT NULL DEFAULT 'ECB'
);

ALTER TABLE public.fx_rates ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "fx_rates_select_authenticated" ON public.fx_rates;
CREATE POLICY "fx_rates_select_authenticated" ON public.fx_rates
  FOR SELECT TO authenticated USING (true);

-- No anon access; no insert/update/delete policy for any API role (service role bypasses RLS).
REVOKE ALL ON public.fx_rates FROM anon, PUBLIC;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON public.fx_rates FROM authenticated;
GRANT SELECT ON public.fx_rates TO authenticated;

INSERT INTO public.fx_rates (currency, rate_to_gbp, fetched_at, source)
VALUES ('GBP', 1, now(), 'seed')
ON CONFLICT (currency) DO NOTHING;

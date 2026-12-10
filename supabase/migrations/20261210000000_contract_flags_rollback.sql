-- Rollback of 20261210000000_contract_flags.sql. Drops the flag table (derived data: the next contract read re-creates every
-- flag that still applies; the stored values themselves live in conferences / pricing_tiers and are untouched).
SET LOCAL lock_timeout = '10s';
DROP TABLE IF EXISTS public.contract_flags;

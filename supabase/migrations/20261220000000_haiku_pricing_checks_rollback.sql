-- Rollback of 20261220000000_haiku_pricing_checks.sql. Drops the "already checked" record (derived data: the next weekly run
-- simply reads those events again; prices live in pricing_tiers and are untouched).
SET LOCAL lock_timeout = '10s';
DROP TABLE IF EXISTS public.haiku_pricing_checks;

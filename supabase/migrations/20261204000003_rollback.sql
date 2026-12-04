-- Rollback of 20261204000003_fx_rates.sql. Drops the table and its rates (refetched by the weekly job after re-applying).
DROP TABLE IF EXISTS public.fx_rates;

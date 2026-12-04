-- Rollback of 20261204000001_non_clinical.sql. Not applied automatically.
-- Nothing else depends on the column yet; apply AFTER any code that reads
-- conferences.is_non_clinical (view, facets, home_preview, website) is reverted.
SET LOCAL lock_timeout = '10s';
DROP TRIGGER IF EXISTS conferences_set_is_non_clinical ON public.conferences;
DROP FUNCTION IF EXISTS public.conferences_set_is_non_clinical();
DROP INDEX IF EXISTS public.conferences_archived_is_non_clinical_idx;
ALTER TABLE public.conferences DROP COLUMN IF EXISTS is_non_clinical;
DROP FUNCTION IF EXISTS public.is_non_clinical(text, text, text);

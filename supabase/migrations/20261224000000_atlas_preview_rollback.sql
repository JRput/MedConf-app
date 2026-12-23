-- Rollback for 20261224000000_atlas_preview: removes the public teaser function. Nothing else depends on it in the
-- database; the website's /atlas teaser then shows its "map unavailable" state.
DROP FUNCTION IF EXISTS public.atlas_preview();

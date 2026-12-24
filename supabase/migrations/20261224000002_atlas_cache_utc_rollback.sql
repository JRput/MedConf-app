-- Rollback for 20261224000002_atlas_cache_utc: the functions follow the caller's time zone again.
ALTER FUNCTION public.atlas_cache_get(text) RESET timezone;
ALTER FUNCTION public.atlas_data_live()     RESET timezone;
ALTER FUNCTION public.atlas_data()          RESET timezone;
ALTER FUNCTION public.atlas_preview()       RESET timezone;

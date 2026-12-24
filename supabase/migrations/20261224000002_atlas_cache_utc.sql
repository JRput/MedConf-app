-- Migration 20261224000002_atlas_cache_utc — follow-up to 20261224000001_atlas_hardening (automated security review).
-- A caller can set its own session time zone (PostgREST `Prefer: timezone=…`), which moves current_date. The shared
-- Atlas copy checks `generated = current_date`, so alternating time zones could force a rebuild on every call or store
-- a copy built for another day. Every function in the chain now runs in UTC, whatever the caller's setting
-- (a function's SET applies to everything it runs, including the directory_events view).
-- Undo: 20261224000002_atlas_cache_utc_rollback.sql.
ALTER FUNCTION public.atlas_cache_get(text) SET timezone = 'UTC';
ALTER FUNCTION public.atlas_data_live()     SET timezone = 'UTC';
ALTER FUNCTION public.atlas_data()          SET timezone = 'UTC';
ALTER FUNCTION public.atlas_preview()       SET timezone = 'UTC';

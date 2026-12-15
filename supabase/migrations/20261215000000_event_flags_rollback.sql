-- Rollback of 20261215000000_event_flags.sql: removes the admin flag table and its read function (flags are lost).
SET LOCAL lock_timeout = '10s';
DROP FUNCTION IF EXISTS public.admin_event_flags(text);
DROP TABLE IF EXISTS public.event_flags;

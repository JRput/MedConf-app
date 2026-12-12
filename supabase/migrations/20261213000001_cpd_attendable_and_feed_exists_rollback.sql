-- Rollback of 20261213000001_cpd_attendable_and_feed_exists.sql: drops the two functions it created.
-- Nothing else was changed by the migration, so nothing else is restored.
-- Effect: the website's "Did you attend?" lists and dashboard card show nothing (the RPC is missing -> they hide),
-- and the feed route answers 404 for a valid token with no saved live events (the pre-D-FX1 behaviour).
-- No BEGIN/COMMIT (the applier wraps).
SET LOCAL lock_timeout = '10s';

DROP FUNCTION IF EXISTS public.calendar_feed_token_exists(uuid);
DROP FUNCTION IF EXISTS public.my_attendable_events(integer);

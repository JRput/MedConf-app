-- Rollback of 20261204000000_notifications_conference_ids.sql.
-- Data caveat: the recorded id lists are lost; the website then shows every batched alert as it did before.
ALTER TABLE public.notifications DROP COLUMN IF EXISTS conference_ids;

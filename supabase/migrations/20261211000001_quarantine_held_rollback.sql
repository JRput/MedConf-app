-- Rollback of 20261211000001_quarantine_held.sql. Drops the held state of the holding table (incl. RD6's 'superseded'
-- decisions: the whole decision column goes, so nothing of the wider CHECK is left behind).
-- WARNING: held entries still waiting for a decision become ordinary-looking copies (their values were never applied, so
-- nothing on the live site changes) - list them first (tools/held_changes.py list) and decide or export them. After the
-- rollback database.py cannot record held changes: the brake then applies nothing over the limit and logs an ERROR (fail
-- safe), so roll back the code first or accept that braked changes wait until the columns return.
SET LOCAL lock_timeout = '10s';
DROP INDEX IF EXISTS public.idx_data_quarantine_held_open;
ALTER TABLE public.data_quarantine DROP CONSTRAINT IF EXISTS data_quarantine_decided_check;
ALTER TABLE public.data_quarantine DROP CONSTRAINT IF EXISTS data_quarantine_decision_check;
ALTER TABLE public.data_quarantine
  DROP COLUMN IF EXISTS decision,
  DROP COLUMN IF EXISTS decided_at,
  DROP COLUMN IF EXISTS held_at;

-- 20261211000001: RD4 mass-change brake (owner decision 2026-12-11 item 8, standing rule R8) - the "held" state of the
-- holding table. Board: MISSION_BOARD_DATA_ACCURACY.md wave RD (RD4).
--
-- A run that would change the same field on more than 10 % of a source's live events (minimum 5 rows) does not apply those
-- changes: medconf-scraper/database.py records each one in data_quarantine with held_at set (old_value = the stored value,
-- new_value = {proposed, written, key, evidence, held: {live, limit, changes}, ...}, reason_code = why it would have been
-- applied). The owner decides with medconf-scraper/tools/held_changes.py (approve | reject, by source and field).
--
--   held_at     when the brake held the change (NULL = an ordinary copy of a removed / refused value)
--   decided_at  when the owner decided (NULL = still waiting; never purged while NULL)
--   decision    'approved' (applied by held_changes.py) | 'rejected' (value stays) | 'superseded' (RD6: closed without
--               applying - the row changed since the change was held, or the entry duplicates another open one)
--
-- Additive only: three nullable columns, two CHECKs that every existing row (all NULL) satisfies, one partial index. No row is
-- changed. Idempotent to re-apply. No BEGIN/COMMIT (the applier wraps it in one transaction).
SET LOCAL lock_timeout = '10s';

ALTER TABLE public.data_quarantine
  ADD COLUMN IF NOT EXISTS held_at    TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS decided_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS decision   TEXT;

DO $$
BEGIN
  -- RD6: 'superseded' added. Idempotent: a check from an earlier draft of this file (approved / rejected only) is replaced -
  -- it is only ever wider, so every row that satisfied the old check satisfies the new one.
  IF EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'data_quarantine_decision_check'
             AND pg_get_constraintdef(oid) NOT LIKE '%superseded%') THEN
    ALTER TABLE public.data_quarantine DROP CONSTRAINT data_quarantine_decision_check;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'data_quarantine_decision_check') THEN
    ALTER TABLE public.data_quarantine
      ADD CONSTRAINT data_quarantine_decision_check
      CHECK (decision IS NULL OR decision IN ('approved', 'rejected', 'superseded'));
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'data_quarantine_decided_check') THEN
    -- a decision only on a held entry, and decided_at and decision always together
    ALTER TABLE public.data_quarantine
      ADD CONSTRAINT data_quarantine_decided_check
      CHECK ((decision IS NULL) = (decided_at IS NULL) AND (decided_at IS NULL OR held_at IS NOT NULL));
  END IF;
END $$;

-- the open queue (tools/held_changes.py list, source_health_report.py, the brake's "already held" check)
CREATE INDEX IF NOT EXISTS idx_data_quarantine_held_open
  ON public.data_quarantine (source_id, field)
  WHERE held_at IS NOT NULL AND decided_at IS NULL;

COMMENT ON COLUMN public.data_quarantine.held_at IS
  'RD4 mass-change brake: set when a change was HELD (not applied) for the owner''s approval; NULL = an ordinary copy';
COMMENT ON COLUMN public.data_quarantine.decided_at IS 'RD4: when the owner approved / rejected the held change (NULL = waiting)';
COMMENT ON COLUMN public.data_quarantine.decision IS
  'RD4: approved | rejected | superseded (RD6: closed unapplied - row changed since / duplicate) (tools/held_changes.py)';

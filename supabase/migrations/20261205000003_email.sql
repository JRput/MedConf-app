-- ============================================================
-- Email data layer (UX Brief C, section 2 and 5) -- 2026-12-05
--   1. notification_preferences: email_digest / email_reminders (default false, opt-in),
--      email_token uuid (UNIQUE, NOT NULL, the unsubscribe secret), digest_last_sent_at
--   2. public.email_outbox: queue + audit of every email the senders build. NO recipient address is
--      stored (resolved from auth.users at send time). Service-role only: RLS on, no policies,
--      all table privileges revoked from PUBLIC / anon / authenticated.
--   3. public.email_unsubscribe(p_token uuid, p_kind text) RETURNS text ('ok' | 'invalid'),
--      SECURITY DEFINER, fixed search_path, kind in digest | reminders | all, idempotent,
--      EXECUTE for anon + authenticated (the website calls it with the anon key). Returns text only.
--   4. public._erase_user_contributions(uid) (account deletion, internal) also deletes the user's
--      email_outbox rows explicitly (ON DELETE CASCADE covers the same rows).
-- Access: anon gets exactly one new thing, EXECUTE on email_unsubscribe. No service key on Vercel.
-- Layout choices: kind / mode / status are CHECK-constrained text (as the contract says), kind and
-- period_key are NOT NULL because they are part of the idempotency key.
-- No BEGIN/COMMIT (the applier wraps). Rollback: 20261205000003_rollback.sql.
-- Checks: 20261205000003_checks.txt.
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- ------------------------------------------------------------
-- 1. preferences
-- ------------------------------------------------------------
-- A volatile default (gen_random_uuid) is evaluated per row, so every existing row gets its own token.
ALTER TABLE public.notification_preferences
  ADD COLUMN IF NOT EXISTS email_digest         boolean     NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS email_reminders      boolean     NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS email_token          uuid        NOT NULL DEFAULT gen_random_uuid(),
  ADD COLUMN IF NOT EXISTS digest_last_sent_at  timestamptz;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint
                 WHERE conname = 'notification_preferences_email_token_key'
                   AND conrelid = 'public.notification_preferences'::regclass) THEN
    ALTER TABLE public.notification_preferences
      ADD CONSTRAINT notification_preferences_email_token_key UNIQUE (email_token);
  END IF;
END $$;

-- ------------------------------------------------------------
-- 2. email_outbox (service-role only)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.email_outbox (
  id                  uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id             uuid        NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  kind                text        NOT NULL CHECK (kind IN ('digest','reminder')),
  period_key          text        NOT NULL,   -- ISO week for digests, reminder id for reminders
  subject             text        NOT NULL,
  payload             jsonb       NOT NULL,   -- {html, text, unsubscribe_url}; never an address
  status              text        NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','sent','failed','skipped')),
  mode                text        NOT NULL CHECK (mode IN ('test','live')),
  attempts            integer     NOT NULL DEFAULT 0,
  provider_message_id text,
  error               text,
  created_at          timestamptz DEFAULT now(),
  sent_at             timestamptz,
  UNIQUE (user_id, kind, period_key)
);

ALTER TABLE public.email_outbox ENABLE ROW LEVEL SECURITY;   -- and no policy: clients see nothing
REVOKE ALL ON TABLE public.email_outbox FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.email_outbox TO service_role;

-- ------------------------------------------------------------
-- 3. email_unsubscribe
-- ------------------------------------------------------------
-- Returns 'ok' when the token exists and the kind is valid (also when nothing needed changing),
-- 'invalid' otherwise. Never returns row data. A row is written only when a switch is still on.
CREATE OR REPLACE FUNCTION public.email_unsubscribe(p_token uuid, p_kind text)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_id       uuid;
  v_digest   boolean;
  v_reminders boolean;
BEGIN
  IF p_token IS NULL OR p_kind IS NULL OR p_kind NOT IN ('digest', 'reminders', 'all') THEN
    RETURN 'invalid';
  END IF;

  SELECT np.id, np.email_digest, np.email_reminders
    INTO v_id, v_digest, v_reminders
    FROM public.notification_preferences np
   WHERE np.email_token = p_token;
  IF v_id IS NULL THEN
    RETURN 'invalid';
  END IF;

  IF (p_kind IN ('digest', 'all') AND v_digest) OR (p_kind IN ('reminders', 'all') AND v_reminders) THEN
    UPDATE public.notification_preferences
       SET email_digest    = CASE WHEN p_kind IN ('digest', 'all')    THEN false ELSE email_digest END,
           email_reminders = CASE WHEN p_kind IN ('reminders', 'all') THEN false ELSE email_reminders END
     WHERE id = v_id;
  END IF;
  RETURN 'ok';
END $$;

REVOKE ALL ON FUNCTION public.email_unsubscribe(uuid, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.email_unsubscribe(uuid, text) TO anon, authenticated;

-- ------------------------------------------------------------
-- 4. account deletion: the internal erase function also removes the outbox rows
-- ------------------------------------------------------------
-- Same text as 20261101000000_account_deletion.sql plus the email_outbox DELETE. Runs from the BEFORE
-- DELETE trigger on auth.users, so delete_my_account() and dashboard / GoTrue deletions both reach it.
CREATE OR REPLACE FUNCTION public._erase_user_contributions(uid UUID)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, auth AS $$
BEGIN
  -- Same key as the insert trigger: a concurrent insert by this user waits, then fails its FK.
  PERFORM pg_advisory_xact_lock(hashtext(uid::text));
  -- Transaction-local marker read by community_contributions_before_update().
  PERFORM set_config('medconf.account_deletion', 'on', true);

  -- Queued / sent emails for this user (also covered by ON DELETE CASCADE; explicit so it is auditable).
  DELETE FROM public.email_outbox WHERE user_id = uid;

  -- Unpublished contributions go (their facts / tiers cascade).
  DELETE FROM public.community_contributions
   WHERE user_id = uid AND status NOT IN ('published', 'merged');

  -- Published / merged contributions stay, anonymised.
  UPDATE public.community_contributions
     SET user_id = NULL, note = NULL, evidence_url = NULL
   WHERE user_id = uid;
END $$;

REVOKE ALL ON FUNCTION public._erase_user_contributions(UUID) FROM PUBLIC, anon, authenticated;

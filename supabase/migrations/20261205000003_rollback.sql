-- Rollback of 20261205000003_email.sql: restores the 20261101000000 internal deletion function text
-- verbatim, then drops the unsubscribe function, the outbox table (and any queued emails with it) and
-- the four preference columns (the unique constraint goes with its column).
SET LOCAL lock_timeout = '10s';

CREATE OR REPLACE FUNCTION public._erase_user_contributions(uid UUID)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, auth AS $$
BEGIN
  -- Same key as the insert trigger: a concurrent insert by this user waits, then fails its FK.
  PERFORM pg_advisory_xact_lock(hashtext(uid::text));
  -- Transaction-local marker read by community_contributions_before_update().
  PERFORM set_config('medconf.account_deletion', 'on', true);

  -- Unpublished contributions go (their facts / tiers cascade).
  DELETE FROM public.community_contributions
   WHERE user_id = uid AND status NOT IN ('published', 'merged');

  -- Published / merged contributions stay, anonymised.
  UPDATE public.community_contributions
     SET user_id = NULL, note = NULL, evidence_url = NULL
   WHERE user_id = uid;
END $$;

REVOKE ALL ON FUNCTION public._erase_user_contributions(UUID) FROM PUBLIC, anon, authenticated;

DROP FUNCTION IF EXISTS public.email_unsubscribe(uuid, text);
DROP TABLE IF EXISTS public.email_outbox;
ALTER TABLE public.notification_preferences
  DROP COLUMN IF EXISTS email_digest,
  DROP COLUMN IF EXISTS email_reminders,
  DROP COLUMN IF EXISTS email_token,
  DROP COLUMN IF EXISTS digest_last_sent_at;

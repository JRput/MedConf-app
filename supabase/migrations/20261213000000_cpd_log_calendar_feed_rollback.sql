-- Rollback of 20261213000000_cpd_log_calendar_feed.sql, in reverse order:
--   6. restores the 20261205000003_email.sql internal deletion function text verbatim
--      (delete_my_account() itself was not changed by the migration, so there is nothing to restore there);
--   5. drops the feed function; 4. the two token functions and calendar_feed_tokens (every feed link dies);
--   3. drops user_profiles.cpd_year_start_month (its CHECK goes with it);
--   2. drops cpd_prompt_dismissals; 1. drops cpd_entries (EVERY user's CPD log and reflections with it --
--      export first if the table holds real data) and its trigger function.
-- No BEGIN/COMMIT (the applier wraps).
SET LOCAL lock_timeout = '10s';

-- 6 ---------------------------------------------------------------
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

-- 5 ---------------------------------------------------------------
DROP FUNCTION IF EXISTS public.calendar_feed_events(uuid);

-- 4 ---------------------------------------------------------------
DROP FUNCTION IF EXISTS public.reset_calendar_feed_token();
DROP FUNCTION IF EXISTS public.calendar_feed_token();
DROP TABLE IF EXISTS public.calendar_feed_tokens;

-- 3 ---------------------------------------------------------------
ALTER TABLE public.user_profiles DROP COLUMN IF EXISTS cpd_year_start_month;

-- 2 ---------------------------------------------------------------
DROP TABLE IF EXISTS public.cpd_prompt_dismissals;

-- 1 ---------------------------------------------------------------
DROP TABLE IF EXISTS public.cpd_entries;   -- policies, indexes and the trigger go with the table
DROP FUNCTION IF EXISTS public.cpd_entries_before_update();

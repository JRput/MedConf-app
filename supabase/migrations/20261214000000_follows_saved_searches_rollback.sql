-- Rollback of 20261214000000_follows_saved_searches.sql, in reverse order:
--   4. restores the 20261213000000_cpd_log_calendar_feed.sql internal deletion function text verbatim
--      (delete_my_account() itself was not changed by the migration, so there is nothing to restore there);
--   3. drops notifications.sections (its CHECK goes with it; alerts keep their title, body and conference_ids);
--   2. drops saved_searches (EVERY user's saved searches with it) and its trigger function;
--   1. drops user_follows (EVERY user's follows with it) and its trigger function.
-- Deploy order: the website and the alert job tolerate both tables and the column being absent (the website
-- shows an error state on the follow / saved-search controls; the job logs "not available" and sends the
-- specialty section only), so the rollback is safe with the code still deployed.
-- No BEGIN/COMMIT (the applier wraps).
SET LOCAL lock_timeout = '10s';

-- 4 ---------------------------------------------------------------
CREATE OR REPLACE FUNCTION public._erase_user_contributions(uid UUID)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, auth AS $$
BEGIN
  -- Same key as the insert trigger: a concurrent insert by this user waits, then fails its FK.
  PERFORM pg_advisory_xact_lock(hashtext(uid::text));
  -- Transaction-local marker read by community_contributions_before_update().
  PERFORM set_config('medconf.account_deletion', 'on', true);

  -- Queued / sent emails for this user (also covered by ON DELETE CASCADE; explicit so it is auditable).
  DELETE FROM public.email_outbox WHERE user_id = uid;

  -- Brief D: CPD log (with reflections), "did you attend?" dismissals and the calendar feed token
  -- (also covered by ON DELETE CASCADE; explicit so it is auditable).
  DELETE FROM public.cpd_entries WHERE user_id = uid;
  DELETE FROM public.cpd_prompt_dismissals WHERE user_id = uid;
  DELETE FROM public.calendar_feed_tokens WHERE user_id = uid;

  -- Unpublished contributions go (their facts / tiers cascade).
  DELETE FROM public.community_contributions
   WHERE user_id = uid AND status NOT IN ('published', 'merged');

  -- Published / merged contributions stay, anonymised.
  UPDATE public.community_contributions
     SET user_id = NULL, note = NULL, evidence_url = NULL
   WHERE user_id = uid;
END $$;

REVOKE ALL ON FUNCTION public._erase_user_contributions(UUID) FROM PUBLIC, anon, authenticated;

-- 3 ---------------------------------------------------------------
ALTER TABLE public.notifications DROP CONSTRAINT IF EXISTS notifications_sections_check;
ALTER TABLE public.notifications DROP COLUMN IF EXISTS sections;

-- 2 ---------------------------------------------------------------
DROP TABLE IF EXISTS public.saved_searches;
DROP FUNCTION IF EXISTS public.saved_searches_before_insert();

-- 1 ---------------------------------------------------------------
DROP TABLE IF EXISTS public.user_follows;
DROP FUNCTION IF EXISTS public.user_follows_before_insert();

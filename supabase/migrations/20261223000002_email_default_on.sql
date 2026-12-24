-- Reminder and weekly digest emails are ON by default (Rai, 2026-12-23), for current and new users.
-- Every email says how to turn them off (Settings or the unsubscribe link); privacy.md says the same.
-- Run ONCE: re-running the UPDATE would switch back on anyone who has turned them off since.
-- When this ran, nobody had ever switched these emails on or off, so no choice was overwritten.
ALTER TABLE public.notification_preferences
  ALTER COLUMN email_digest SET DEFAULT true,
  ALTER COLUMN email_reminders SET DEFAULT true;
UPDATE public.notification_preferences SET email_digest = true, email_reminders = true;
-- Users who finished sign-up but have no preferences row yet (no row = no unsubscribe token = no email).
INSERT INTO public.notification_preferences (id)
  SELECT p.id FROM public.user_profiles p WHERE p.profile_completed_at IS NOT NULL
  ON CONFLICT (id) DO NOTHING;

-- New users start with both emails off again. Existing users keep their current setting; to switch everyone off too, run:
--   UPDATE public.notification_preferences SET email_digest = false, email_reminders = false;
ALTER TABLE public.notification_preferences
  ALTER COLUMN email_digest SET DEFAULT false,
  ALTER COLUMN email_reminders SET DEFAULT false;

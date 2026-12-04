// Fixed, friendly copy for reminder save failures. Raw Supabase text is never shown to the user.

export const REMINDER_SAVE_FAILED = "We couldn't save that reminder. Please try again."
export const REMINDER_DUPLICATE = 'You already have a reminder of this type for this event.'
export const REMINDER_SWITCH_OFF_FAILED = "We couldn't switch that reminder off. Please try again."

/** Maps a Supabase/Postgres error to fixed copy. Only the code is inspected. */
export function reminderErrorMessage(err: { code?: string | null } | null | undefined): string {
  return err?.code === '23505' ? REMINDER_DUPLICATE : REMINDER_SAVE_FAILED
}

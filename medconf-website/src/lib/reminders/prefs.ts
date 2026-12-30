// Auto-reminder preferences (UX Brief B). Pure, so a mocked client can test it.

export const AUTO_REMIND_COLUMNS = ['auto_remind_abstract', 'auto_remind_early_bird', 'auto_remind_start'] as const
export type AutoRemindColumn = (typeof AUTO_REMIND_COLUMNS)[number]
export type AutoRemindPrefs = Record<AutoRemindColumn, boolean>

export const AUTO_REMIND_LABELS: Record<AutoRemindColumn, string> = {
  auto_remind_abstract: 'The day abstracts open, and 7 days before the deadline',
  auto_remind_early_bird: '7 days before early-bird prices end',
  auto_remind_start: '3 days before the event starts',
}

export const AUTO_REMIND_HELP = 'Applies to events you save from now on.'
/** Shown after a successful unsave (UX Brief B, section 1 item 4). */
export const UNSAVE_TOAST = 'Removed. Automatic reminders cancelled; reminders you set yourself are kept.'

export const AUTO_REMIND_ERROR = 'Could not update your reminder setting. Please try again.'

/** A missing row, or a missing or null column, means on. */
export function autoRemindPrefsFromRow(row: Partial<Record<AutoRemindColumn, boolean | null>> | null | undefined): AutoRemindPrefs {
  return {
    auto_remind_abstract: row?.auto_remind_abstract ?? true,
    auto_remind_early_bird: row?.auto_remind_early_bird ?? true,
    auto_remind_start: row?.auto_remind_start ?? true,
  }
}

type PrefsClient = {
  from: (table: string) => {
    upsert: (row: Record<string, unknown>, opts: { onConflict: string }) => PromiseLike<{ error: unknown }>
  }
}

/** Upsert the preferences row keyed by the user id, exactly as the specialty-alert toggle does. */
export async function saveAutoRemindPref(
  supabase: PrefsClient,
  userId: string,
  column: AutoRemindColumn,
  enabled: boolean,
): Promise<{ ok: boolean }> {
  try {
    const { error } = await supabase
      .from('notification_preferences')
      .upsert({ id: userId, [column]: enabled }, { onConflict: 'id' })
    return { ok: !error }
  } catch {
    return { ok: false }
  }
}

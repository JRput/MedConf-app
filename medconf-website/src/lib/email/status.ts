// Email rollout status (UX Brief C). One place reads NEXT_PUBLIC_EMAIL_STATUS.
// `coming_soon` (default): the email switches are disabled for everyone but admins.
// `live`: everyone can switch emails on.

export type EmailStatus = 'coming_soon' | 'live'

export function emailStatus(raw: string | undefined = process.env.NEXT_PUBLIC_EMAIL_STATUS): EmailStatus {
  return raw?.trim().toLowerCase() === 'live' ? 'live' : 'coming_soon'
}

export const EMAIL_COLUMNS = ['email_digest', 'email_reminders'] as const
export type EmailColumn = (typeof EMAIL_COLUMNS)[number]
export type EmailPrefs = Record<EmailColumn, boolean>

export const EMAIL_LABELS: Record<EmailColumn, string> = {
  email_digest: 'Weekly digest (Mondays)',
  email_reminders: 'Email me my reminders',
}

export const EMAIL_ERROR = 'Could not update your email setting. Please try again.'
export const EMAIL_TEST_NOTE = 'Test mode — emails only reach the shared testers'
export const EMAIL_COMING_SOON = 'Coming soon'

/** On by default since 2026-12-23 (migration 20261223000002): only an explicit false means off. */
export function emailPrefsFromRow(row: Partial<Record<EmailColumn, boolean | null>> | null | undefined): EmailPrefs {
  return { email_digest: row?.email_digest !== false, email_reminders: row?.email_reminders !== false }
}

/**
 * Whether the email switches can be used. Not live: only admins (isAdmin true)
 * can toggle, everyone else (including while the admin check loads) sees them disabled.
 */
export function emailSwitchState(status: EmailStatus, isAdmin: boolean | null): { disabled: boolean; note: string | null } {
  if (status === 'live') return { disabled: false, note: null }
  if (isAdmin === true) return { disabled: false, note: EMAIL_TEST_NOTE }
  return { disabled: true, note: EMAIL_COMING_SOON }
}

type PrefsClient = {
  from: (table: string) => {
    upsert: (row: Record<string, unknown>, opts: { onConflict: string }) => PromiseLike<{ error: unknown }>
  }
}

/** Upsert the preferences row keyed by the user id only, as the other toggles do. */
export async function saveEmailPref(
  supabase: PrefsClient,
  userId: string,
  column: EmailColumn,
  enabled: boolean,
): Promise<{ ok: boolean }> {
  try {
    const { error } = await supabase.from('notification_preferences').upsert({ id: userId, [column]: enabled }, { onConflict: 'id' })
    return { ok: !error }
  } catch {
    return { ok: false }
  }
}

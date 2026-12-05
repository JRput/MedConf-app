// Pure reminder helpers (no React, no Supabase) so they are unit-tested directly.
import type { UserReminder, ReminderType } from '@/lib/types'

/**
 * Patch written when a user switches an automatic reminder off. It becomes a cancelled MANUAL row:
 * the save trigger's upsert only touches rows with source = 'auto', so neither saving again,
 * unsaving, nor resync can bring it back.
 */
export function switchOffPatch(now: Date = new Date()): { status: 'cancelled'; source: 'manual'; updated_at: string } {
  return { status: 'cancelled', source: 'manual', updated_at: now.toISOString() }
}

/**
 * Splits a conference's reminders into the "Set automatically" list and the user's own list
 * (switched-off rows included).
 *
 * When the event is NOT saved, automatic rows (source 'auto') are hidden whatever their status:
 * unsaving cancels them in the database, and showing them as "Switched off" with "Turn back on"
 * would be misleading. Sent automatic rows stay as history. Manual rows are never touched.
 */
export function partitionReminders(reminders: UserReminder[], saved = true): { auto: UserReminder[]; own: UserReminder[] } {
  const isLiveAuto = (r: UserReminder) => r.source === 'auto' && r.status === 'scheduled'
  const auto = saved ? reminders.filter(isLiveAuto) : []
  const own = reminders.filter((r) => {
    if (isLiveAuto(r)) return false
    if (!saved && r.source === 'auto' && r.status !== 'sent') return false
    return true
  })
  return { auto, own }
}

/** The existing row on the unique key (type + lead time) for this user and conference; the target date is not part of the key. */
export function findSlot(reminders: UserReminder[], type: ReminderType, leadDays: number): UserReminder | undefined {
  return reminders.find((r) => r.reminder_type === type && r.lead_time_days === leadDays)
}

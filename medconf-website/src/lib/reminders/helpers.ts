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

/** Splits a conference's reminders into the "Set automatically" list and the user's own list (switched-off rows included). */
export function partitionReminders(reminders: UserReminder[]): { auto: UserReminder[]; own: UserReminder[] } {
  const auto = reminders.filter((r) => r.source === 'auto' && r.status === 'scheduled')
  const own = reminders.filter((r) => !(r.source === 'auto' && r.status === 'scheduled'))
  return { auto, own }
}

/** The existing row on the unique key (type + lead time) for this user and conference; the target date is not part of the key. */
export function findSlot(reminders: UserReminder[], type: ReminderType, leadDays: number): UserReminder | undefined {
  return reminders.find((r) => r.reminder_type === type && r.lead_time_days === leadDays)
}

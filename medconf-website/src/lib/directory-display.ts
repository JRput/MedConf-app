// Pure display helpers for the directory row / card (kinetic T4). No data access.

/** An event counts as "New" for this many days after it was added. */
export const NEW_EVENT_DAYS = 7

/** Fields a row may carry for display only; the view model adds `createdAt` when the mapper supplies it. */
export type WithCreatedAt = { createdAt?: string | null }

/**
 * True when `createdAt` (an ISO timestamp or date) falls within the last `days` days of `now`.
 * Missing, unparseable or future timestamps are never "new" — the chip is a claim we only make with evidence.
 */
export function isNewEvent(createdAt: string | null | undefined, now: Date = new Date(), days: number = NEW_EVENT_DAYS): boolean {
  if (!createdAt) return false
  const t = Date.parse(createdAt)
  if (!Number.isFinite(t)) return false
  const age = now.getTime() - t
  if (age < 0) return false
  return age <= days * 24 * 60 * 60 * 1000
}

/** Toast shown after a successful save (with an Undo action); the unsave text lives in lib/reminders/prefs.ts. */
export const SAVE_TOAST = 'Saved · reminders set'

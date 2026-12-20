// Pure display helpers for the directory row / card (kinetic T4). No data access.

/** An event counts as "New" for this many days after it was added. */
export const NEW_EVENT_DAYS = 7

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
export const SAVE_TOAST = 'Saved'
/** Second line of the save toast. True for every user, including those who switched automatic reminders off. */
export const SAVE_TOAST_DESCRIPTION = "We'll remind you before its key dates unless you've turned reminders off in Settings."


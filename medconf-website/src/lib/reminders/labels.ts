// Pure helpers for reminder and early-bird copy. No React, no Supabase, so they are unit-tested directly.

const MS_DAY = 86_400_000

/** "on the day" / "1 day before" / "7 days before". */
export function leadDaysLabel(days: number): string {
  if (days === 0) return 'on the day'
  return `${days} day${days === 1 ? '' : 's'} before`
}

/** Whole days from `today` to an ISO date (both read as UTC calendar dates). Null for an unreadable date. */
export function daysBetween(todayIso: string, targetIso: string | null | undefined): number | null {
  if (!targetIso || !/^\d{4}-\d{2}-\d{2}/.test(targetIso)) return null
  const a = Date.parse(todayIso.slice(0, 10))
  const b = Date.parse(targetIso.slice(0, 10))
  if (Number.isNaN(a) || Number.isNaN(b)) return null
  return Math.round((b - a) / MS_DAY)
}

/** Earliest early-bird deadline that is today or later, or null. Mirrors the view's next_early_bird_deadline. */
export function nextEarlyBirdDate(
  tiers: Array<{ is_early_bird?: boolean | null; early_bird_deadline: string | null }>,
  todayIso: string,
): string | null {
  const dates = tiers
    .map((t) => t.early_bird_deadline)
    .filter((d): d is string => !!d && /^\d{4}-\d{2}-\d{2}/.test(d) && d.slice(0, 10) >= todayIso)
    .map((d) => d.slice(0, 10))
    .sort()
  return dates[0] ?? null
}

/** "12 Dec" in UK order. */
export function shortDate(iso: string): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`)
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })
}

/** Row label "Early bird ends 12 Dec", only when the date is today or within `withinDays` (default 30). */
export function earlyBirdRowLabel(deadline: string | null | undefined, todayIso: string, withinDays = 30): string | null {
  const n = daysBetween(todayIso, deadline)
  if (n === null || n < 0 || n > withinDays || !deadline) return null
  return `Early bird ends ${shortDate(deadline)}`
}

/** The early-bird window used by the "Early bird ending soon" filter: today to today + 14 days, inclusive. */
export function earlyBirdSoonWindow(today = new Date()): { from: string; to: string } {
  const from = today.toISOString().slice(0, 10)
  const to = new Date(today.getTime() + 14 * MS_DAY).toISOString().slice(0, 10)
  return { from, to }
}

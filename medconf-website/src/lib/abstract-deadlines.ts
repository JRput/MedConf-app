// The public "Abstract deadlines" page's words and grouping (owner, 30 Dec 2026). Pure, so it is tested without a server.

import type { PublicDeadline } from '@/lib/preview'
import { daysBetween } from '@/lib/calendar'

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
export const monthName = (iso: string) => MONTHS[Number(iso.slice(5, 7)) - 1]

export const DEADLINES_PATH = '/abstract-deadlines'
/** The members' view of the same list. */
export const DEADLINES_DIRECTORY_HREF = '/conferences?abstractsOpen=1'

/** The year people are looking for: from September, calls are mostly for next year's meetings. */
export function deadlinesYear(today: string): number {
  const [y, m] = today.split('-').map(Number)
  return m >= 9 ? y + 1 : y
}

export function daysLeftLabel(deadline: string, today: string): string {
  const n = daysBetween(today, deadline)
  if (n <= 0) return 'Closes today'
  return n === 1 ? 'Closes tomorrow' : `${n} days left`
}

/** Consecutive months, in the order received (soonest first). */
export function deadlinesByMonth(rows: readonly PublicDeadline[]): Array<{ key: string; label: string; rows: PublicDeadline[] }> {
  const out: Array<{ key: string; label: string; rows: PublicDeadline[] }> = []
  for (const r of rows) {
    const key = r.abstract_deadline.slice(0, 7)
    if (out.at(-1)?.key !== key) out.push({ key, label: `${monthName(key)} ${key.slice(0, 4)}`, rows: [] })
    out.at(-1)!.rows.push(r)
  }
  return out
}

/** "Leeds, United Kingdom", "Online" or null. */
export function deadlinePlace(r: Pick<PublicDeadline, 'event_format' | 'city' | 'country'>): string | null {
  if (r.event_format === 'online') return 'Online'
  return [r.city, r.country].filter(Boolean).join(', ') || null
}

export function moreDeadlinesText(hidden: number): string {
  return `${hidden.toLocaleString('en-GB')} more abstract ${hidden === 1 ? 'deadline' : 'deadlines'} — create a free account to see them all, search by specialty and get a reminder before each one closes.`
}

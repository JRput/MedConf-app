// src/lib/event/key-dates.ts
// The event page's key-dates timeline: which dates to show, in what order, with what chip. Pure (no I/O, no
// clock: `today` is passed in), so the page, the .ics export and the tests agree.
//
// Points, in date order: Today, then whichever of these exist and are not in the past:
//   Abstracts open (an exact day that is still ahead), Abstracts close (only while the call is open by the page's own rule), Early bird ends (the earliest future
//   early_bird_deadline among the loaded tiers), Starts (start date, or a course hub's next session).
// If only "Today" would remain the timeline is not shown (empty list).

import { daysBetween } from '@/lib/calendar'
import { relativeDays } from '@/lib/format'

export type KeyDateKind = 'today' | 'abstractsopen' | 'abstracts' | 'earlybird' | 'starts'
export type KeyDateTone = 'danger' | 'warning' | 'neutral'

export interface KeyDate {
  kind: KeyDateKind
  label: string
  /** YYYY-MM-DD */
  iso: string
  /** "20 Dec", or "16 Jan 2027" when the year is not the current one. */
  display: string
  /** Whole days from today (0 = today). */
  days: number
  /** "in 27 days" / "tomorrow" / "today"; null for the Today point. */
  chip: string | null
  /** Chip tone. Deadlines: danger <= 7 days, warning <= 30, else neutral. Starts are always neutral. Never clay. */
  tone: KeyDateTone | null
}

export interface KeyDateInput {
  /** YYYY-MM-DD, the viewer's today. */
  today: string
  /** The exact day submissions open; shown only while the call is not open yet. */
  abstractOpens?: string | null
  abstractDeadline?: string | null
  /** The page's own rule (isAbstractEffectivelyOpen). A closed call never appears. */
  abstractOpen?: boolean
  tiers?: readonly { early_bird_deadline?: string | null }[]
  /** Start date, or for a course hub its next session; null when the page shows no start date. */
  startsOn?: string | null
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const ISO = /^(\d{4})-(\d{2})-(\d{2})/

export function formatKeyDate(iso: string, today: string): string {
  const m = ISO.exec(iso)
  if (!m) return iso
  const base = `${Number(m[3])} ${MONTHS[Number(m[2]) - 1]}`
  return m[1] === today.slice(0, 4) ? base : `${base} ${m[1]}`
}

export function deadlineTone(days: number): KeyDateTone {
  return days <= 7 ? 'danger' : days <= 30 ? 'warning' : 'neutral'
}

const day = (v: string | null | undefined) => (v && ISO.test(v) ? v.slice(0, 10) : null)

export function selectKeyDates(input: KeyDateInput): KeyDate[] {
  const { today } = input
  const out: KeyDate[] = []
  const add = (kind: Exclude<KeyDateKind, 'today'>, label: string, iso: string | null, deadline: boolean) => {
    if (!iso) return
    const days = daysBetween(today, iso)
    if (days < 0) return
    out.push({
      kind,
      label,
      iso,
      display: formatKeyDate(iso, today),
      days,
      chip: relativeDays(days),
      tone: deadline ? deadlineTone(days) : 'neutral',
    })
  }

  if (!input.abstractOpen) add('abstractsopen', 'Abstracts open', day(input.abstractOpens), false)
  // A call that has not opened yet still shows when it closes, next to the day it opens.
  const opensLater = out.length > 0
  if (input.abstractOpen || opensLater) add('abstracts', 'Abstracts close', day(input.abstractDeadline), true)

  const earlyBirds = (input.tiers ?? [])
    .map((t) => day(t.early_bird_deadline))
    .filter((d): d is string => !!d && daysBetween(today, d) >= 0)
    .sort()
  add('earlybird', 'Early bird ends', earlyBirds[0] ?? null, true)

  add('starts', 'Starts', day(input.startsOn), false)

  if (out.length === 0) return []
  // Stable sort: equal dates keep abstracts, early bird, starts order.
  out.sort((a, b) => a.days - b.days)
  return [
    { kind: 'today', label: 'Today', iso: today, display: formatKeyDate(today, today), days: 0, chip: null, tone: null },
    ...out,
  ]
}

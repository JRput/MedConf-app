// src/lib/profile/dashboard-home.ts
//
// Pure logic behind the personal home's top card (KINETIC_PLAN §5.6): "Next up" (live countdown to the nearest
// date among the user's saved events) or "Get set up" (three guided steps). Nothing here fetches anything: the
// dashboard page feeds in the rows it already loads.
import { SITE_NAME } from '@/lib/site'

export type NextUpKind = 'abstract' | 'early-bird' | 'start'

/** The slice of a saved DirectoryEvent this module reads. */
export interface NextUpEvent {
  id: number
  name: string
  startDate: string | null
  endDate?: string | null
  abstractDeadline: string | null
  /** The call for abstracts is open (false = not open yet, so its deadline is not actionable). */
  abstractOpen?: boolean
  nextEarlyBirdDeadline?: string | null
  /** On-demand rows store the access deadline in start_date, which is not a start. */
  isOnDemand?: boolean
}

export interface NextUp {
  eventId: number
  name: string
  kind: NextUpKind
  /** YYYY-MM-DD the user is counting down to. */
  date: string
  /** Plain-English line for the date, e.g. "Abstract submission closes". */
  verb: string
}

export const NEXT_UP_VERB: Record<NextUpKind, string> = {
  abstract: 'Abstract submission closes',
  'early-bird': 'Early-bird price ends',
  start: 'Event starts',
}

/** Tie-break on the same day: an abstract deadline beats an early-bird end beats a start. */
const KIND_PRIORITY: Record<NextUpKind, number> = { abstract: 0, 'early-bird': 1, start: 2 }

const ISO_DAY = /^(\d{4})-(\d{2})-(\d{2})/

/** Local YYYY-MM-DD for a Date (the user's own "today", not UTC). */
export function localIsoDay(d: Date): string {
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
}

/**
 * The nearest upcoming date (today included) across every saved event's abstract deadline, early-bird end and
 * start date. Null when there is nothing dated ahead.
 */
export function pickNextUp(events: NextUpEvent[], now: Date): NextUp | null {
  const today = localIsoDay(now)
  let best: (NextUp & { rank: number }) | null = null

  const consider = (event: NextUpEvent, kind: NextUpKind, date: string | null | undefined) => {
    const day = date ? ISO_DAY.exec(date)?.[0] : undefined
    if (!day || day < today) return
    const candidate = { eventId: event.id, name: event.name, kind, date: day, verb: NEXT_UP_VERB[kind], rank: KIND_PRIORITY[kind] }
    if (
      !best ||
      day < best.date ||
      (day === best.date && (candidate.rank < best.rank || (candidate.rank === best.rank && event.id < best.eventId)))
    ) {
      best = candidate
    }
  }

  for (const event of events) {
    if (event.abstractOpen !== false) consider(event, 'abstract', event.abstractDeadline)
    consider(event, 'early-bird', event.nextEarlyBirdDeadline)
    if (!event.isOnDemand) consider(event, 'start', event.startDate)
  }
  if (!best) return null
  const { rank: _rank, ...next } = best as NextUp & { rank: number }
  void _rank
  return next
}

/**
 * Keeps "Next up" current on a page that stays open: once the picked date is before today (local) it is
 * re-picked from the same saved list; until then it stays. Falls back to the old pick when nothing is ahead.
 */
export function advanceNextUp(current: NextUp, events: NextUpEvent[], now: Date): NextUp {
  if (current.date >= localIsoDay(now)) return current
  return pickNextUp(events, now) ?? current
}

/** The instant the countdown runs to: the end of a deadline day, the very start of a start day (local time). */
export function countdownTarget(next: Pick<NextUp, 'kind' | 'date'>): Date {
  const [y, m, d] = next.date.split('-').map(Number)
  return next.kind === 'start' ? new Date(y, m - 1, d, 0, 0, 0) : new Date(y, m - 1, d, 23, 59, 59)
}

export interface Countdown {
  days: number
  hours: number
  minutes: number
  /** Inside 7 days: the only time the countdown turns the urgent colour. */
  urgent: boolean
  /** The target has passed. */
  done: boolean
}

export function countdownBetween(target: Date, now: Date): Countdown {
  const ms = target.getTime() - now.getTime()
  if (!Number.isFinite(ms) || ms <= 0) return { days: 0, hours: 0, minutes: 0, urgent: true, done: true }
  const totalMinutes = Math.floor(ms / 60_000)
  return {
    days: Math.floor(totalMinutes / 1440),
    hours: Math.floor((totalMinutes % 1440) / 60),
    minutes: totalMinutes % 60,
    urgent: ms < 7 * 86_400_000,
    done: false,
  }
}

/** Whole days from `today` (local) to an ISO day; negative when past; null when unparsable. */
export function daysFromToday(dateIso: string | null | undefined, now: Date): number | null {
  const m = dateIso ? ISO_DAY.exec(dateIso) : null
  if (!m) return null
  const target = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
  const base = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())
  return Math.round((target - base) / 86_400_000)
}

/** Days until the soonest early-bird end among these events (today = 0); null when none is ahead. */
export function soonestEarlyBirdDays(events: Array<{ nextEarlyBirdDeadline?: string | null }>, now: Date): number | null {
  let min: number | null = null
  for (const e of events) {
    const d = daysFromToday(e.nextEarlyBirdDeadline, now)
    if (d !== null && d >= 0 && (min === null || d < min)) min = d
  }
  return min
}

/** "ends today" / "ends tomorrow" / "ends in N days" for the clay early-bird marker. */
export function earlyBirdEndsLabel(days: number): string {
  if (days <= 0) return 'ends today'
  if (days === 1) return 'ends tomorrow'
  return `ends in ${days} days`
}

// ---------------------------------------------------------------- Get set up

export type SetupStepId = 'specialty' | 'save' | 'calendar'

export interface SetupStep {
  id: SetupStepId
  label: string
  /** Where the step's button goes. */
  href: string
  cta: string
  done: boolean
}

/**
 * The three guided steps. `calendarSubscribed` is null when the page does not know (the dashboard never loads the
 * calendar-feed token, so it passes null): the step is then NEVER ticked automatically, it only offers the link.
 */
export function setupSteps(input: { specialtySlug: string | null; savedCount: number; calendarSubscribed: boolean | null }): SetupStep[] {
  return [
    {
      id: 'specialty',
      label: 'Choose your specialty',
      href: '/settings',
      cta: 'Choose',
      done: !!input.specialtySlug,
    },
    {
      id: 'save',
      label: 'Save your first event. Reminders set themselves.',
      href: '/conferences',
      cta: 'Browse events',
      done: input.savedCount > 0,
    },
    {
      id: 'calendar',
      label: `Add ${SITE_NAME} to your phone calendar`,
      href: '/calendar#subscribe-heading',
      cta: 'Set up',
      done: input.calendarSubscribed === true,
    },
  ]
}

export function setupProgress(steps: SetupStep[]): { done: number; total: number; fraction: number } {
  const total = steps.length
  const done = steps.filter((s) => s.done).length
  return { done, total, fraction: total ? done / total : 0 }
}

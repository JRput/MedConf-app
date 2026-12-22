import { describe, expect, it } from 'vitest'
import {
  advanceNextUp,
  countdownBetween,
  countdownTarget,
  daysFromToday,
  earlyBirdEndsLabel,
  localIsoDay,
  pickNextUp,
  setupProgress,
  setupSteps,
  soonestEarlyBirdDays,
  type NextUpEvent,
} from '../dashboard-home'

const NOW = new Date(2026, 11, 20, 10, 30, 0) // 20 Dec 2026, 10:30 local

const ev = (over: Partial<NextUpEvent> & { id: number }): NextUpEvent => ({
  name: `Event ${over.id}`,
  startDate: null,
  abstractDeadline: null,
  ...over,
})

describe('pickNextUp', () => {
  it('returns null when there is nothing dated ahead', () => {
    expect(pickNextUp([], NOW)).toBeNull()
    expect(pickNextUp([ev({ id: 1, startDate: '2026-12-01', abstractDeadline: '2026-11-01' })], NOW)).toBeNull()
  })

  it('picks the nearest date across abstract, early-bird and start', () => {
    const events = [
      ev({ id: 1, startDate: '2027-03-10', abstractDeadline: '2027-01-23', abstractOpen: true }),
      ev({ id: 2, startDate: '2027-02-01', nextEarlyBirdDeadline: '2027-01-05' }),
      ev({ id: 3, startDate: '2027-06-01' }),
    ]
    expect(pickNextUp(events, NOW)).toEqual({
      eventId: 2,
      name: 'Event 2',
      kind: 'early-bird',
      date: '2027-01-05',
      verb: 'Early-bird price ends',
    })
  })

  it('counts today as upcoming and ignores yesterday', () => {
    expect(pickNextUp([ev({ id: 1, abstractDeadline: '2026-12-20', abstractOpen: true })], NOW)?.date).toBe('2026-12-20')
    expect(pickNextUp([ev({ id: 1, abstractDeadline: '2026-12-19', abstractOpen: true })], NOW)).toBeNull()
  })

  it('ignores an abstract deadline when the call is not open, and an on-demand "start"', () => {
    const events = [
      ev({ id: 1, abstractDeadline: '2027-01-02', abstractOpen: false, startDate: '2027-09-01' }),
      ev({ id: 2, isOnDemand: true, startDate: '2027-01-01' }),
    ]
    const next = pickNextUp(events, NOW)
    expect(next).toMatchObject({ eventId: 1, kind: 'start', date: '2027-09-01' })
  })

  it('breaks a same-day tie: abstract, then early-bird, then start, then lowest id', () => {
    const day = '2027-01-10'
    const a = ev({ id: 5, startDate: day })
    const b = ev({ id: 4, nextEarlyBirdDeadline: day })
    const c = ev({ id: 9, abstractDeadline: day, abstractOpen: true })
    expect(pickNextUp([a, b, c], NOW)?.kind).toBe('abstract')
    expect(pickNextUp([a, b], NOW)?.kind).toBe('early-bird')
    expect(pickNextUp([ev({ id: 7, startDate: day }), ev({ id: 3, startDate: day })], NOW)?.eventId).toBe(3)
  })
})

describe('countdown', () => {
  it('runs to the end of a deadline day and the start of a start day', () => {
    const deadline = countdownTarget({ kind: 'abstract', date: '2026-12-23' })
    expect([deadline.getHours(), deadline.getMinutes()]).toEqual([23, 59])
    const start = countdownTarget({ kind: 'start', date: '2026-12-23' })
    expect([start.getHours(), start.getMinutes()]).toEqual([0, 0])
  })

  it('splits into days / hours / minutes and is urgent only inside 7 days', () => {
    const within = countdownBetween(new Date(2026, 11, 23, 14, 45, 0), NOW) // 3d 4h 15m
    expect(within).toEqual({ days: 3, hours: 4, minutes: 15, urgent: true, done: false })
    const far = countdownBetween(new Date(2027, 0, 23, 23, 59, 59), NOW)
    expect(far.urgent).toBe(false)
    expect(far.days).toBe(34)
    const edge = countdownBetween(new Date(2026, 11, 27, 10, 30, 0), NOW) // exactly 7 days
    expect(edge.urgent).toBe(false)
  })

  it('is done once the target passed', () => {
    expect(countdownBetween(new Date(2026, 11, 20, 9, 0, 0), NOW)).toMatchObject({ done: true, days: 0, hours: 0 })
  })
})

describe('days and early-bird helpers', () => {
  it('daysFromToday counts local calendar days', () => {
    expect(daysFromToday('2026-12-20', NOW)).toBe(0)
    expect(daysFromToday('2026-12-25', NOW)).toBe(5)
    expect(daysFromToday('2026-12-19', NOW)).toBe(-1)
    expect(daysFromToday(null, NOW)).toBeNull()
    expect(daysFromToday('soon', NOW)).toBeNull()
  })

  it('soonestEarlyBirdDays ignores past and empty values', () => {
    expect(
      soonestEarlyBirdDays(
        [{ nextEarlyBirdDeadline: '2026-12-01' }, { nextEarlyBirdDeadline: '2026-12-27' }, { nextEarlyBirdDeadline: '2026-12-22' }, {}],
        NOW
      )
    ).toBe(2)
    expect(soonestEarlyBirdDays([], NOW)).toBeNull()
  })

  it('earlyBirdEndsLabel reads in plain English', () => {
    expect(earlyBirdEndsLabel(0)).toBe('ends today')
    expect(earlyBirdEndsLabel(1)).toBe('ends tomorrow')
    expect(earlyBirdEndsLabel(5)).toBe('ends in 5 days')
  })

  it('localIsoDay uses the local calendar day', () => {
    expect(localIsoDay(new Date(2026, 0, 5, 23, 59))).toBe('2026-01-05')
  })
})

describe('setupSteps', () => {
  it('ticks specialty when set and save when anything is saved', () => {
    const steps = setupSteps({ specialtySlug: 'oncology', savedCount: 0, calendarSubscribed: null })
    expect(steps.map((s) => [s.id, s.done])).toEqual([
      ['specialty', true],
      ['save', false],
      ['calendar', false],
    ])
    expect(setupSteps({ specialtySlug: null, savedCount: 2, calendarSubscribed: null }).map((s) => s.done)).toEqual([false, true, false])
  })

  it('never ticks the calendar step unless the page knows a feed exists', () => {
    expect(setupSteps({ specialtySlug: 'x', savedCount: 1, calendarSubscribed: null })[2].done).toBe(false)
    expect(setupSteps({ specialtySlug: 'x', savedCount: 1, calendarSubscribed: false })[2].done).toBe(false)
    expect(setupSteps({ specialtySlug: 'x', savedCount: 1, calendarSubscribed: true })[2].done).toBe(true)
  })

  it('links the calendar step to the subscribe panel and reports progress', () => {
    const steps = setupSteps({ specialtySlug: 'x', savedCount: 1, calendarSubscribed: null })
    expect(steps[2].href).toBe('/calendar#subscribe-heading')
    expect(setupProgress(steps)).toEqual({ done: 2, total: 3, fraction: 2 / 3 })
    expect(setupProgress([])).toEqual({ done: 0, total: 0, fraction: 0 })
  })

  it('uses plain wording with no em dash', () => {
    for (const s of setupSteps({ specialtySlug: null, savedCount: 0, calendarSubscribed: null })) expect(s.label).not.toMatch(/[—–]/)
  })
})

describe('advanceNextUp', () => {
  const events: NextUpEvent[] = [
    { id: 1, name: 'Past one', startDate: '2027-03-01', abstractDeadline: '2027-01-10' },
    { id: 2, name: 'Later one', startDate: '2027-04-01', abstractDeadline: '2027-02-20' },
  ]
  const current = { eventId: 1, name: 'Past one', kind: 'abstract' as const, date: '2027-01-10', verb: 'Abstract submission closes' }

  it('keeps the pick while its day is today or ahead', () => {
    expect(advanceNextUp(current, events, new Date(2027, 0, 10, 15, 0))).toBe(current)
  })
  it('re-picks from the saved list once the day has passed', () => {
    const next = advanceNextUp(current, events, new Date(2027, 0, 11, 0, 5))
    expect(next.date).toBe('2027-02-20')
    expect(next.eventId).toBe(2)
  })
  it('keeps the old pick when nothing is left ahead', () => {
    expect(advanceNextUp(current, [], new Date(2028, 0, 1))).toBe(current)
  })
})

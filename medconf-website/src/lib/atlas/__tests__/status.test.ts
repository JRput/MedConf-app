import { describe, expect, it } from 'vitest'
import { abstractStatus, deadlinePill } from '@/lib/event/abstract-status'
import { CLOSING_SOON_DAYS, STATUS_PRIORITY, bestStatus, pinStatus, statusSummary } from '@/lib/atlas/status'

const TODAY = '2026-12-23'

describe('pin status (the site-wide abstract rule)', () => {
  it('closing soon = open with a deadline 0–14 days away, the same window as the helper’s warning pill', () => {
    expect(CLOSING_SOON_DAYS).toBe(14)
    for (const [deadline, want] of [
      ['2026-12-23', 'closing'],
      ['2027-01-06', 'closing'],
      ['2027-01-07', 'open'],
      ['2026-12-22', 'closed'],
    ] as const) {
      expect(pinStatus({ open: true, deadline, note: null }, TODAY)).toBe(want)
    }
    // the helper's own pill: "close in N days" up to 14, "Abstracts open" from 15
    expect(deadlinePill(14).text).toBe('Abstracts close in 14 days')
    expect(deadlinePill(15).text).toBe('Abstracts open')
  })

  it('maps every helper state to one of the four pin colours', () => {
    const cases: [Parameters<typeof abstractStatus>[0], string, string][] = [
      [{ open: true, deadline: '2027-03-01', note: null }, 'open-dated', 'open'],
      [{ open: true, deadline: null, note: 'Call for abstracts — see page for submission date' }, 'open-undated', 'open'],
      [{ open: false, deadline: '2026-01-01', note: null }, 'closed', 'closed'],
      [{ open: false, deadline: null, note: 'Abstract submission — closed' }, 'closed', 'closed'],
      [{ open: false, deadline: null, note: 'Posters welcome' }, 'call-listed', 'none'],
      [{ open: false, deadline: '2027-03-01', note: null }, 'dated-unconfirmed', 'none'],
      [{ open: false, deadline: null, note: null }, 'none', 'none'],
    ]
    for (const [input, kind, colour] of cases) {
      expect(abstractStatus(input, TODAY).kind).toBe(kind)
      expect(pinStatus(input, TODAY)).toBe(colour)
    }
  })

  it('priority is closing soon > open > none > closed', () => {
    expect(STATUS_PRIORITY).toEqual(['closing', 'open', 'none', 'closed'])
    expect(bestStatus({ closing: 1, open: 5, none: 9, closed: 9 })).toBe('closing')
    expect(bestStatus({ closing: 0, open: 1, none: 9, closed: 9 })).toBe('open')
    expect(bestStatus({ closing: 0, open: 0, none: 1, closed: 9 })).toBe('none')
    expect(bestStatus({ closing: 0, open: 0, none: 0, closed: 3 })).toBe('closed')
  })

  it('says the status in words', () => {
    expect(statusSummary({ closing: 2, open: 50, none: 400, closed: 3 })).toBe('Abstracts: 2 closing soon · 50 open')
    expect(statusSummary({ closing: 0, open: 1200, none: 0, closed: 0 })).toBe('Abstracts: 1,200 open')
    expect(statusSummary({ closing: 0, open: 0, none: 4, closed: 1 })).toBe('No open calls for abstracts')
    expect(statusSummary({ closing: 0, open: 0, none: 0, closed: 2 })).toBe('Abstract calls closed')
  })
})

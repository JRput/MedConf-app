import { describe, it, expect } from 'vitest'
import { leadDaysLabel, daysBetween, nextEarlyBirdDate, earlyBirdRowLabel, earlyBirdSoonWindow, shortDate } from '../labels'

describe('leadDaysLabel', () => {
  it('uses the singular for one day', () => expect(leadDaysLabel(1)).toBe('1 day before'))
  it('uses the plural otherwise', () => {
    expect(leadDaysLabel(3)).toBe('3 days before')
    expect(leadDaysLabel(7)).toBe('7 days before')
  })
})

describe('daysBetween', () => {
  it('counts calendar days', () => expect(daysBetween('2026-12-04', '2026-12-18')).toBe(14))
  it('is negative for the past', () => expect(daysBetween('2026-12-04', '2026-12-01')).toBe(-3))
  it('returns null for missing or unreadable dates', () => {
    expect(daysBetween('2026-12-04', null)).toBeNull()
    expect(daysBetween('2026-12-04', 'soon')).toBeNull()
  })
})

describe('nextEarlyBirdDate', () => {
  const tiers = [
    { early_bird_deadline: '2026-11-01' },
    { early_bird_deadline: '2027-01-15' },
    { early_bird_deadline: '2026-12-10' },
    { early_bird_deadline: null },
  ]
  it('picks the earliest date that is not in the past', () => expect(nextEarlyBirdDate(tiers, '2026-12-04')).toBe('2026-12-10'))
  it('includes today', () => expect(nextEarlyBirdDate(tiers, '2026-12-10')).toBe('2026-12-10'))
  it('returns null when every date has passed', () => expect(nextEarlyBirdDate(tiers, '2027-02-01')).toBeNull())
})

describe('earlyBirdRowLabel', () => {
  it('labels a date inside 30 days', () => expect(earlyBirdRowLabel('2026-12-12', '2026-12-04')).toBe('Early bird ends 12 Dec'))
  it('labels today', () => expect(earlyBirdRowLabel('2026-12-04', '2026-12-04')).toBe('Early bird ends 4 Dec'))
  it('is null beyond 30 days, in the past, or missing', () => {
    expect(earlyBirdRowLabel('2027-02-01', '2026-12-04')).toBeNull()
    expect(earlyBirdRowLabel('2026-12-01', '2026-12-04')).toBeNull()
    expect(earlyBirdRowLabel(null, '2026-12-04')).toBeNull()
  })
  it('formats a short date without a timezone shift', () => expect(shortDate('2026-03-01')).toBe('1 Mar'))
})

describe('earlyBirdSoonWindow', () => {
  it('runs from today to today plus 14 days', () => {
    expect(earlyBirdSoonWindow(new Date('2026-12-04T10:00:00Z'))).toEqual({ from: '2026-12-04', to: '2026-12-18' })
  })
})

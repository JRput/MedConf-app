import { describe, expect, it } from 'vitest'
import { selectKeyDates, formatKeyDate, deadlineTone } from '../key-dates'
import { yourGradePrice, yourGradeIndices } from '../your-grade'

const today = '2026-12-20'

describe('selectKeyDates', () => {
  it('orders Today, then dates ascending, with chips and tones', () => {
    const r = selectKeyDates({
      today,
      abstractDeadline: '2027-01-16',
      abstractOpen: true,
      tiers: [{ early_bird_deadline: '2027-02-06' }],
      startsOn: '2027-03-11',
    })
    expect(r.map((d) => d.kind)).toEqual(['today', 'abstracts', 'earlybird', 'starts'])
    expect(r[0]).toMatchObject({ label: 'Today', display: '20 Dec', chip: null, tone: null })
    expect(r[1]).toMatchObject({ days: 27, chip: 'in 27 days', tone: 'warning', display: '16 Jan 2027' })
    expect(r[3].tone).toBe('neutral')
  })

  it('puts a start before a later deadline when the dates say so', () => {
    const r = selectKeyDates({ today, startsOn: '2026-12-28', tiers: [{ early_bird_deadline: '2027-01-02' }] })
    expect(r.map((d) => d.kind)).toEqual(['today', 'starts', 'earlybird'])
  })

  it('omits abstracts when the call is closed', () => {
    const r = selectKeyDates({ today, abstractDeadline: '2027-01-16', abstractOpen: false, startsOn: '2027-03-11' })
    expect(r.map((d) => d.kind)).toEqual(['today', 'starts'])
  })

  it('drops past dates and keeps today itself', () => {
    const r = selectKeyDates({
      today,
      abstractDeadline: '2026-12-01',
      abstractOpen: true,
      tiers: [{ early_bird_deadline: '2026-12-20' }],
      startsOn: '2026-11-01',
    })
    expect(r.map((d) => d.kind)).toEqual(['today', 'earlybird'])
    expect(r[1].chip).toBe('today')
    expect(r[1].tone).toBe('danger')
  })

  it('uses the earliest FUTURE early bird and ignores tiers without one', () => {
    const r = selectKeyDates({
      today,
      tiers: [{ early_bird_deadline: null }, { early_bird_deadline: '2026-11-01' }, { early_bird_deadline: '2027-03-01' }, { early_bird_deadline: '2027-02-01' }],
    })
    expect(r.map((d) => d.iso)).toEqual([today, '2027-02-01'])
  })

  it('is empty when only Today would remain', () => {
    expect(selectKeyDates({ today })).toEqual([])
    expect(selectKeyDates({ today, tiers: [{ early_bird_deadline: null }], startsOn: '2026-01-01' })).toEqual([])
  })

  it('takes a course hub next session through startsOn', () => {
    const r = selectKeyDates({ today, startsOn: '2027-04-02' })
    expect(r.map((d) => d.kind)).toEqual(['today', 'starts'])
  })
})

describe('helpers', () => {
  it('adds the year only when it differs', () => {
    expect(formatKeyDate('2026-12-31', today)).toBe('31 Dec')
    expect(formatKeyDate('2027-01-02', today)).toBe('2 Jan 2027')
  })
  it('tones deadlines', () => {
    expect(deadlineTone(7)).toBe('danger')
    expect(deadlineTone(8)).toBe('warning')
    expect(deadlineTone(30)).toBe('warning')
    expect(deadlineTone(31)).toBe('neutral')
  })
})

describe('your grade', () => {
  const today = '2026-12-20'
  const tiers = [
    { tier_label: 'Consultant', price_gbp: 300, currency: 'GBP' },
    { tier_label: 'Registrar', price_gbp: 150, currency: 'GBP' },
    { tier_label: 'Registrar early bird', price_gbp: 120, currency: 'GBP' },
  ]
  it('finds the matching rows', () => {
    expect(yourGradeIndices('Registrar', tiers)).toEqual([1, 2])
  })
  it('quotes the grade price under the site rules (lowest matching, a range when they differ)', () => {
    const p = yourGradePrice('Registrar', tiers, today)
    // "Registrar early bird" has no known deadline, so it is not offered as "Your price" (F5 H-1: correct beats complete)
    expect(p).toMatchObject({ min: 150, max: 150, currency: 'GBP', grade: 'Registrar' })
  })
  it('matches nothing for Other, no grade, or community tiers', () => {
    expect(yourGradePrice('Other', tiers, today)).toBeNull()
    expect(yourGradePrice(null, tiers, today)).toBeNull()
    expect(yourGradePrice('Registrar', tiers.map((t) => ({ ...t, fromCommunity: true })), today)).toBeNull()
  })
  it('never shows a member-only free rate as the price: the paid non-member rate is the price', () => {
    const p = yourGradePrice(
      'Registrar',
      [
        { tier_label: 'Registrar - Member', price_gbp: 0, currency: 'GBP' },
        { tier_label: 'Registrar - Non-member', price_gbp: 150, currency: 'GBP' },
      ],
      today,
    )
    expect(p).toMatchObject({ min: 150, max: 150, memberFree: true })
    expect(p?.min).not.toBe(0)
  })
  it('a member-only free rate on its own reads "members only", never a plain free price', () => {
    const p = yourGradePrice('Registrar', [{ tier_label: 'Registrar - Member', price_gbp: 0, currency: 'GBP' }], today)
    expect(p).toMatchObject({ membersOnly: true })
  })
  it('ignores an early-bird tier whose deadline has passed', () => {
    const t = [
      { tier_label: 'Registrar early bird', price_gbp: 0, currency: 'GBP', is_early_bird: true, early_bird_deadline: '2026-12-19' },
      { tier_label: 'Registrar', price_gbp: 150, currency: 'GBP' },
    ]
    expect(yourGradePrice('Registrar', t, today)).toMatchObject({ min: 150, max: 150 })
    // still counted on its deadline day
    expect(yourGradePrice('Registrar', [{ ...t[0], price_gbp: 90, early_bird_deadline: today }, t[1]], today)).toMatchObject({ min: 90 })
  })
  it('gives nothing when the only match is an expired early bird', () => {
    const t = [{ tier_label: 'Registrar early bird', price_gbp: 100, currency: 'GBP', is_early_bird: true, early_bird_deadline: '2026-01-01' }]
    expect(yourGradePrice('Registrar', t, today)).toBeNull()
  })
  it('gives nothing for mixed currencies or on-request tiers', () => {
    expect(
      yourGradePrice('Registrar', [
        { tier_label: 'Registrar - Member', price_gbp: 100, currency: 'GBP' },
        { tier_label: 'Registrar - Non-member', price_gbp: 120, currency: 'EUR' },
      ], today),
    ).toBeNull()
    expect(yourGradePrice('Registrar', [{ tier_label: 'Registrar (price on request)', price_gbp: 50, currency: 'GBP' }], today)).toBeNull()
  })
})

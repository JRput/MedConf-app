import { describe, expect, it } from 'vitest'
import { selectKeyDates, formatKeyDate, deadlineTone } from '../key-dates'
import { pickYourPrice, yourGradeIndices } from '../your-grade'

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
  const tiers = [
    { tier_label: 'Consultant', price_gbp: 300, currency: 'GBP' },
    { tier_label: 'Registrar', price_gbp: 150, currency: 'GBP' },
    { tier_label: 'Registrar early bird', price_gbp: 120, currency: 'GBP' },
  ]
  it('quotes the cheapest matching ticket', () => {
    expect(pickYourPrice('Registrar', tiers)?.price_gbp).toBe(120)
    expect(yourGradeIndices('Registrar', tiers)).toEqual([1, 2])
  })
  it('matches nothing for Other, no grade, or community tiers', () => {
    expect(pickYourPrice('Other', tiers)).toBeNull()
    expect(pickYourPrice(null, tiers)).toBeNull()
    expect(pickYourPrice('Registrar', tiers.map((t) => ({ ...t, fromCommunity: true })))).toBeNull()
  })
})

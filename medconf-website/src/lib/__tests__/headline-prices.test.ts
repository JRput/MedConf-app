import { describe, expect, it } from 'vitest'
import { headlinePrices, headlineSummaryText, headlinesByEvent, parseTierLabel, type HeadlineTier } from '../headline-prices'

function tier(label: string, price: number, extra: Partial<HeadlineTier> = {}): HeadlineTier {
  return { tier_label: label, price_gbp: price, currency: 'GBP', session_id: null, is_early_bird: false, early_bird_deadline: null, ...extra }
}
const eur = (label: string, price: number, extra: Partial<HeadlineTier> = {}) => tier(label, price, { currency: 'EUR', ...extra })
const view = (items: ReturnType<typeof headlinePrices>) => items.map((h) => `${h.label} ${h.text}`)

describe('parseTierLabel', () => {
  it('understands composite labels', () => {
    expect(parseTierLabel('Early registration · ESMO Member in Training')).toMatchObject({ audience: 'trainee', membership: 'member', phase: 'early' })
    expect(parseTierLabel('Full registration · Non ESMO Member')).toMatchObject({ audience: 'standard', membership: 'non_member', phase: 'regular' })
    expect(parseTierLabel('Late registration · Medical Student')).toMatchObject({ audience: 'student', phase: 'late' })
    expect(parseTierLabel('Super early bird · Consultant · Non-member')).toMatchObject({ audience: 'standard', membership: 'non_member', phase: 'early' })
    expect(parseTierLabel('Early career · Delegate')).toMatchObject({ audience: 'trainee' })
  })
  it('reads dates written in the label', () => {
    expect(parseTierLabel('Early bird · until 14 January 2027 · Delegate')).toMatchObject({ phase: 'early', until: '2027-01-14' })
    expect(parseTierLabel('Final rate · from 15 January 2027')).toMatchObject({ phase: 'late', from: '2027-01-15' })
  })
  it('refuses anything it does not fully understand', () => {
    for (const l of ['Bronze pass', 'Patient Advocates', 'Industry delegate', 'Nurse / AHP', 'Day ticket · Saturday', 'Hotel (per night)', 'Conference dinner', 'Trainee student', 'Early late']) {
      expect(parseTierLabel(l), l).toBeNull()
    }
  })
})

describe('headlinePrices', () => {
  it('single price -> one standard price', () => {
    expect(view(headlinePrices([tier('Registration fee', 150)]))).toEqual(['Standard £150'])
    expect(view(headlinePrices([tier('Delegate', 1200, { currency: 'USD' })]))).toEqual(['Standard $1,200'])
    expect(view(headlinePrices([tier('Standard', 0)]))).toEqual(['Standard Free'])
  })

  it('consultant / trainee / student -> three prices in that order', () => {
    const r = headlinePrices([tier('Student', 50), tier('Trainee', 150), tier('Consultant', 300)])
    expect(view(r)).toEqual(['Standard £300', 'Trainee £150', 'Student £50'])
    expect(r.map((h) => h.key)).toEqual(['standard', 'trainee', 'student'])
  })

  it('member vs non-member only when both exist (then capped at three)', () => {
    const both = [tier('Member', 250), tier('Non-member', 350), tier('Trainee', 150), tier('Student', 50)]
    expect(view(headlinePrices(both))).toEqual(['Member £250', 'Non-member £350', 'Trainee £150'])
    expect(view(headlinePrices([tier('Member', 250), tier('Standard', 350)]))).toEqual(['Standard £350'])
    // members only -> no standard price at all -> nothing (never "Member £0" as the whole story)
    expect(headlinePrices([tier('Member', 0), tier('Trainee member', 0)])).toEqual([])
    // non-member only
    expect(view(headlinePrices([tier('Non-member', 400)]))).toEqual(['Non-member £400'])
  })

  it('trainee price qualified by membership when only one side exists', () => {
    const r = headlinePrices([eur('Early registration · ESMO Member', 600, { is_early_bird: true, early_bird_deadline: '2027-01-13' }),
      eur('Early registration · Non ESMO Member', 900, { is_early_bird: true, early_bird_deadline: '2027-01-13' }),
      eur('Early registration · ESMO Member in Training', 300, { is_early_bird: true, early_bird_deadline: '2027-01-13' })], { today: '2026-12-08' })
    expect(view(r)).toEqual(['Member €600', 'Non-member €900', 'Trainee (member) €300'])
  })

  describe('ESMO-style grid (early / late / full columns x member rows)', () => {
    const grid = [
      ['ESMO Member', [600, 750, 900]],
      ['Non ESMO Member', [900, 1050, 1200]],
      ['ESMO Member in Training', [250, 300, 350]],
      ['Patient Advocates', [100, 120, 150]],
      ['Industry', [1400, 1500, 1600]],
    ] as const
    const cols = [['Early registration', true], ['Late registration', false], ['Full registration', false]] as const
    const tiers: HeadlineTier[] = []
    for (const [row, prices] of grid)
      cols.forEach(([col, early], i) =>
        tiers.push(eur(`${col} · ${row}`, prices[i], { is_early_bird: early, early_bird_deadline: early ? '2027-01-13' : null })),
      )

    it('before the early deadline: early prices with the end date', () => {
      const r = headlinePrices(tiers, { today: '2026-12-08' })
      expect(view(r)).toEqual(['Member €600', 'Non-member €900', 'Trainee (member) €250'])
      expect(r[0].phase).toBe('early')
      expect(r[0].note).toBe('Early bird until 13 Jan')
    })
    it('on the deadline day the early price is still current', () => {
      expect(view(headlinePrices(tiers, { today: '2027-01-13' }))[0]).toBe('Member €600')
    })
    it('after it: late vs full cannot be told apart from the data, so nothing is shown', () => {
      expect(headlinePrices(tiers, { today: '2027-01-14' })).toEqual([])
    })
    it('industry and patient rows never become a headline', () => {
      const text = headlineSummaryText(headlinePrices(tiers, { today: '2026-12-08' }))
      expect(text).not.toMatch(/1,?400|100/)
    })
  })

  it('early bird expired -> the regular price, no early note', () => {
    const tiers = [tier('Early bird · Consultant', 300, { is_early_bird: true, early_bird_deadline: '2026-11-30' }), tier('Standard · Consultant', 400)]
    const r = headlinePrices(tiers, { today: '2026-12-08' })
    expect(view(r)).toEqual(['Standard £400'])
    expect(r[0].phase).toBeNull()
    expect(r[0].note).toBeNull()
    expect(view(headlinePrices(tiers, { today: '2026-11-30' }))).toEqual(['Standard £300'])
  })

  it('early bird with no deadline next to a regular price is ambiguous -> nothing', () => {
    expect(headlinePrices([tier('Early bird · Delegate', 300, { is_early_bird: true }), tier('Standard · Delegate', 400)])).toEqual([])
  })

  it('sole early tier whose deadline passed is dropped (never an old price)', () => {
    expect(headlinePrices([tier('Early bird', 300, { is_early_bird: true, early_bird_deadline: '2026-01-01' })], { today: '2026-12-08' })).toEqual([])
  })

  it('dates written in the label pick the phase', () => {
    const tiers = [tier('Early bird · until 14 January 2027 · Delegate', 300), tier('Final rate · from 15 January 2027 · Delegate', 400)]
    expect(view(headlinePrices(tiers, { today: '2027-01-05' }))).toEqual(['Standard £300'])
    const after = headlinePrices(tiers, { today: '2027-02-01' })
    expect(view(after)).toEqual(['Standard £400'])
    expect(after[0].note).toBe('Late registration')
  })

  it('unmappable labels -> empty, never a guess', () => {
    expect(headlinePrices([tier('Bronze pass', 100), tier('Gold pass', 300), tier('Platinum', 900)])).toEqual([])
    expect(headlinePrices([tier('Conference dinner', 85), tier('Hotel · Premier Inn', 120), tier('Refund admin charge', 25)])).toEqual([])
    expect(headlinePrices([tier('Student', 50)])).toEqual([]) // no standard price
    expect(headlinePrices([])).toEqual([])
    expect(headlinePrices(null)).toEqual([])
  })

  it('two different prices for the same category and phase -> nothing', () => {
    expect(headlinePrices([tier('Delegate', 200), tier('Registration fee', 260)])).toEqual([])
    expect(view(headlinePrices([tier('Delegate', 200), tier('Registration fee', 200)]))).toEqual(['Standard £200'])
  })

  it('ignores session-scoped tiers, add-ons, missing currency and bad amounts', () => {
    const r = headlinePrices([
      tier('Consultant', 300, { session_id: 'abc' }),
      tier('Consultant', 400),
      tier('Workshop add-on', 50),
      tier('Trainee', 100, { currency: '' }),
      { tier_label: 'Student', price_gbp: Number('x'), currency: 'GBP' },
    ])
    expect(view(r)).toEqual(['Standard £400'])
  })

  it('drops virtual tickets when in-person ones exist, keeps them for an online-only event', () => {
    expect(view(headlinePrices([tier('In person · Delegate', 500), tier('Virtual · Delegate', 150)]))).toEqual(['Standard £500'])
    expect(view(headlinePrices([tier('Virtual · Delegate', 150)]))).toEqual(['Standard £150'])
  })

  it('numeric strings from PostgREST and mixed currencies keep their own currency', () => {
    const r = headlinePrices([{ tier_label: 'Consultant', price_gbp: '300.00' as unknown as number, currency: 'GBP' }, tier('Trainee', 200, { currency: 'EUR' })])
    expect(view(r)).toEqual(['Standard £300', 'Trainee €200'])
  })
})

describe('BTOG #1628 (owner ruling 2026-12-09)', () => {
  // The five kept tickets: £600 full, £330 concession, £330 non-profit / patient group, £220 per day, £360 +VAT per day
  // industry (non-sponsor). The headline shows only the doctor-relevant prices: £600 and £330.
  const doctorOnly = (tiers: HeadlineTier[]) => {
    const r = headlinePrices(tiers, { today: '2026-12-09' })
    expect(r.map((h) => h.amount)).toEqual([600, 330])
    const text = headlineSummaryText(r)
    expect(text).not.toMatch(/220|360/)
    return r
  }
  it('labels as the scraper stores them from the page (fee_rules sweep)', () => {
    const r = doctorOnly([
      tier('Concessionary rate for All Nurses, AHPs, Screening and Clinical Trial Personnel and All Drs before CCT completion including Medical Students', 330),
      tier('Full rate for Drs with CCT - Consultants, Academic Professors and other senior personnel', 600),
      tier('Per day charge for concessionary and full rate', 220),
      tier('Non-profit and patient group rate', 330),
      tier('Non-sponsors industry rate', 360),
    ])
    expect(view(r)).toEqual(['Standard £600', 'Trainee £330'])
  })
  it('an eligibility list is still read word by word (guards)', () => {
    for (const l of ['Standard rate for nurses', 'Full rate for students', 'Concessionary rate for nurses and AHPs',
      'Full rate for consultants and trainees', 'Full rate for Drs with CCT - industry', 'Concessionary rate for early career members']) {
      expect(parseTierLabel(l), l).toBeNull()
    }
  })
  it('labels as stored today (legacy parser)', () => {
    doctorOnly([tier('Student', 330), tier('Full rate', 600), tier('Per day charge', 220),
      tier('Non-profit and patient group rate', 330), tier('Non-sponsors industry rate', 360)])
  })
})

describe('headlinesByEvent', () => {
  it('groups rows per event and omits events with no mappable tiers', () => {
    const rows = [
      { conference_id: 1, ...tier('Consultant', 300) },
      { conference_id: 1, ...tier('Trainee', 150) },
      { conference_id: 2, ...tier('Bronze pass', 100) },
    ]
    const m = headlinesByEvent(rows)
    expect([...m.keys()]).toEqual([1])
    expect(headlineSummaryText(m.get(1)!)).toBe('Standard £300 · Trainee £150')
  })
  it('an event whose rows may have been cut by the row cap gets no summary', () => {
    const rows = [
      { conference_id: 1, ...tier('Consultant', 300) },
      { conference_id: 2, ...tier('Consultant', 100) },
    ]
    expect([...headlinesByEvent(rows, { truncatedConferenceId: 2 }).keys()]).toEqual([1])
  })
})

// E2-FX1: the blind review's findings on Brief E §2 "Your price", each checked on the exact live labels it named.
// Fixture fixtures/grade_fx1_live_events.json = every live tier (label, amount, currency — public event facts only) of
// the 24 events the review and this fix looked at, taken from the reviewer's 6,312-tier live sample (2026-12-14).
import { describe, it, expect } from 'vitest'
import live from './fixtures/grade_fx1_live_events.json'
import { GRADE_VALUES, analyseTierLabel, gradePriceFrom, isConditionalRate, isIncomeRestricted, matchEventTiers, type Grade } from '@/lib/grade-pricing'

interface LiveRow { conference_id: number; source_id: number; currency: string; price: number | null; label: string }
const ROWS = live as LiveRow[]
const tiersOf = (id: number) => {
  const rows = ROWS.filter((r) => r.conference_id === id).map((r) => ({ tier_label: r.label, price_gbp: r.price, currency: r.currency }))
  expect(rows.length, `fixture holds event ${id}`).toBeGreaterThan(0)
  return rows
}
const REAL = GRADE_VALUES.filter((g): g is Exclude<Grade, 'Other'> => g !== 'Other')
const TRAINING: Grade[] = ['Foundation Doctor', 'Core Trainee', 'Registrar']
/** The distinct labels matched for a grade on an event. */
const matched = (id: number, grade: Grade) => {
  const tiers = tiersOf(id)
  return [...new Set([...matchEventTiers(grade, tiers).keys()].map((i) => tiers[i].tier_label))].sort()
}

describe('H1 — bare stage abbreviations in brackets are stages (RCPsych in Scotland 1749)', () => {
  it('each resident tier is badged for its own stage only', () => {
    expect(matched(1749, 'Foundation Doctor')).toEqual(['Medical Student/Resident (FY)'])
    expect(matched(1749, 'Core Trainee')).toEqual(['Resident Doctor (CT)/Subsidised/Retired'])
    expect(matched(1749, 'Registrar')).toEqual(['SAS/Resident Doctor (ST)/AHP (up to Band 7)'])
    expect(matched(1749, 'Medical Student')).toEqual(['Medical Student/Resident (FY)'])
    expect(matched(1749, 'Allied Health')).toEqual(['SAS/Resident Doctor (ST)/AHP (up to Band 7)'])
  })
  it('the directory price follows: FY £45, CT £85, Registrar £119', () => {
    expect(gradePriceFrom('Foundation Doctor', tiersOf(1749))).toMatchObject({ min: 45, max: 45 })
    expect(gradePriceFrom('Core Trainee', tiersOf(1749))).toMatchObject({ min: 85, max: 85 })
    expect(gradePriceFrom('Registrar', tiersOf(1749))).toMatchObject({ min: 119, max: 119 })
  })
  it('the quoted token is the bracketed word, not letters inside another word', () => {
    expect(analyseTierLabel('Resident Doctor (CT)/Subsidised/Retired').grades['Core Trainee']).toBe('CT')
    expect(analyseTierLabel('Medical Student/Resident (FY)').grades['Foundation Doctor']).toBe('FY')
  })
  it('IMT is a core-training stage ("Resident doctors IMT/STR" = Core Trainee + Registrar, not FY)', () => {
    const a = analyseTierLabel('RCP subscribing members · Resident doctors IMT/STR')
    expect(Object.keys(a.grades).sort()).toEqual(['Core Trainee', 'Registrar'])
  })
  it('a generic tier on an event that splits its trainees by stage stands only for the stages it mentions', () => {
    const tiers = [
      { tier_label: 'Resident (FY)', price_gbp: 40, currency: 'GBP' },
      { tier_label: 'Resident (ST)', price_gbp: 90, currency: 'GBP' },
      { tier_label: 'Trainee', price_gbp: 60, currency: 'GBP' },
    ]
    expect([...matchEventTiers('Core Trainee', tiers).keys()]).toEqual([])
    expect([...matchEventTiers('Foundation Doctor', tiers).keys()]).toEqual([0])
    expect([...matchEventTiers('Registrar', tiers).keys()]).toEqual([1])
  })
})

describe('H2 — a restricting bracket beats the head word (BRS 4368)', () => {
  it('"SFO (Medical Students Only) … Trainee fee" is a medical-student rate, never a trainee one', () => {
    for (const label of [
      'Registration · SFO (Medical Students Only) Member Trainee fee · Advance booking',
      'Registration · SFO (Medical Students Only) Non-Member Trainee fee · Late booking',
    ]) {
      expect(Object.keys(analyseTierLabel(label).grades), label).toEqual(['Medical Student'])
    }
  })
  it('"SFO (Foundation Doctors Only) … Trainee fee" is Foundation Doctor only', () => {
    for (const label of [
      'Registration · SFO (Foundation Doctors Only) Member Trainee fee · Advance booking',
      'Registration · SFO (Foundation Doctors Only) Non-Member Trainee fee · Late booking',
    ]) {
      expect(Object.keys(analyseTierLabel(label).grades), label).toEqual(['Foundation Doctor'])
    }
  })
  it('on the event: FY gets the SFO foundation rows, CT gets nothing, Registrar the ST rows, students the student rows', () => {
    expect(matched(4368, 'Core Trainee')).toEqual([])
    expect(matched(4368, 'Foundation Doctor').every((l) => l.includes('Foundation Doctors Only'))).toBe(true)
    expect(matched(4368, 'Medical Student').every((l) => l.includes('Medical Students Only'))).toBe(true)
    expect(matched(4368, 'Registrar').every((l) => /ST\d-\d/.test(l))).toBe(true)
    expect(gradePriceFrom('Foundation Doctor', tiersOf(4368))).toMatchObject({ min: 90, max: 150 })
    expect(gradePriceFrom('Core Trainee', tiersOf(4368))).toBeNull()
  })
  it('"Young Consultant" is a sub-rate (newly appointed consultants): never badged; "Consultant … fee" still is', () => {
    expect(matched(4368, 'Consultant')).toEqual([
      'Registration · Consultant Member fee · Advance booking', 'Registration · Consultant Member fee · Late booking',
      'Registration · Consultant Non-Member fee · Advance booking', 'Registration · Consultant Non-Member fee · Late booking',
    ])
  })
  it('a gloss naming other families vetoes; an inclusive gloss is ignored', () => {
    expect(analyseTierLabel('Registration · Trainee (Students/Fellows/Nurses) (in-person) · Until 11/05/2027').blocked).toBe('gloss-conflict')
    expect(Object.keys(analyseTierLabel('Standard non-member rate resident doctors (incl Med students, FY, IMT, STR)').grades).sort())
      .toEqual(['Core Trainee', 'Foundation Doctor', 'Registrar'])
  })
})

describe('H3 — bare "Fellow" next to "Full price" is a college discount (RCSEng source 5)', () => {
  for (const id of [507, 508, 509, 539, 715]) {
    it(`event ${id}: no Fellow match, no "from £X for Fellow"`, () => {
      expect(matched(id, 'Fellow')).toEqual([])
      expect(gradePriceFrom('Fellow', tiersOf(id))).toBeNull()
    })
  }
  it('EuroPCR 3493 ("Fellows" next to "Physicians") still matches', () => {
    expect(matched(3493, 'Fellow')).toEqual(['Registration · Fellows · Early', 'Registration · Fellows · Late', 'Registration · Fellows · Regular'])
  })
})

describe('H4 — an unmatched resident tier makes the event\'s trainee rates ambiguous (ESPID 3036)', () => {
  it('no training grade is badged and no trainee "from" price is shown', () => {
    for (const g of TRAINING) {
      expect(matched(3036, g), g).toEqual([])
      expect(gradePriceFrom(g, tiersOf(3036)), g).toBeNull()
    }
  })
  it('ACEP Accelerate 2561 ("Resident/Fellow" rates) is ambiguous for trainees too — "when unsure, match nothing"', () => {
    for (const g of TRAINING) expect(matched(2561, g), g).toEqual([])
  })
  it('"Non-Member in Training" is an in-training rate (the "non-" negates "member"), so ASH / ESGAR stay matched', () => {
    expect(matched(3430, 'Registrar')).toContain('Registration · Non-Member in Training · Best Value')
    expect(matched(3672, 'Registrar')).toEqual(['Registration Fees · ESGAR member / IBUS Member in training', 'Registration Fees · Non-Member in training'])
  })
})

describe('H5 — rates the user cannot buy never give the directory price', () => {
  it('restricted populations are recognised', () => {
    for (const label of [
      'Congress Fees · Trainee and Allied members Reduced Fee (Eligible countries) · Early Registration',
      'Overseas Trainee non-member',
      'Registration · Member Trainee - DC · Advance (Before August 1)',
      'MCH/DNB Trainees/Fellows',
      'International delegate · Trainee',
    ]) expect(isIncomeRestricted(label), label).toBe(true)
    for (const label of ['In person (full conference) · Physician high income countries · Member', 'Registration · Member Trainee · Advance (Before August 1)']) {
      expect(isIncomeRestricted(label), label).toBe(false)
    }
  })
  it('Euroanaesthesia 3006: the eligible-countries rate is neither badged nor the "from"', () => {
    for (const g of TRAINING) {
      expect(matched(3006, g).some((l) => /Eligible countries/.test(l)), g).toBe(false)
      expect(gradePriceFrom(g, tiersOf(3006)), g).toMatchObject({ min: 255, max: 403, currency: 'EUR' })
    }
  })
  it('BAD 3810 "Overseas Trainee" and AIIMS 4181 "MCH/DNB Trainees" match no UK grade', () => {
    for (const g of TRAINING) {
      expect(matched(3810, g), g).toEqual([])
      expect(matched(4181, g), g).toEqual([])
      expect(gradePriceFrom(g, tiersOf(3810)), g).toBeNull()
      expect(gradePriceFrom(g, tiersOf(4181)), g).toBeNull()
    }
  })
  it('IDWeek 2228: "Trainee - DC" rows are not badged; the trainee "from" is the open $50 resident rate', () => {
    for (const g of TRAINING) {
      expect(matched(2228, g).some((l) => / - DC\b/.test(l)), g).toBe(false)
      expect(gradePriceFrom(g, tiersOf(2228)), g).toMatchObject({ min: 50, currency: 'USD' })
    }
  })
  it('accepted-abstract / presenter rates are neither badged (E2-FX2 MED-3) nor the "from" (VITALS 3228, PCR Tokyo 3412)', () => {
    expect(isConditionalRate('Registration · Trainee Accepted Abstract')).toBe(true)
    expect(isConditionalRate('Registration · Presenters [Physicians] · Early')).toBe(true)
    expect(isConditionalRate('Faculty of Public Health member')).toBe(false)
    expect(matched(3228, 'Registrar')).toEqual(['Registration · BSIR Trainee Member'])
    expect(matched(3412, 'Consultant').some((l) => /Presenters/.test(l))).toBe(false)
    expect(gradePriceFrom('Registrar', tiersOf(3228))).toMatchObject({ min: 230, max: 230 })
    expect(gradePriceFrom('Consultant', tiersOf(3228))).toMatchObject({ min: 330, max: 330 })
    expect(gradePriceFrom('Allied Health', tiersOf(3228))).toMatchObject({ min: 210, max: 210 })
    expect(gradePriceFrom('Consultant', tiersOf(3412))).toMatchObject({ min: 42000, max: 42000 })
  })
})

describe('M2 / L2 — a member-only £0 rate is never "Free for <grade>" on its own', () => {
  it('BASL 3560 / ACR 3813: only member rates match and they are free → "Members: free" (membersOnly)', () => {
    for (const g of TRAINING) {
      expect(gradePriceFrom(g, tiersOf(3560)), g).toMatchObject({ min: 0, max: 0, memberFree: true, membersOnly: true })
      expect(gradePriceFrom(g, tiersOf(3813)), g).toMatchObject({ min: 0, max: 0, memberFree: true, membersOnly: true })
    }
    expect(gradePriceFrom('Medical Student', tiersOf(3813))).toMatchObject({ membersOnly: true })
  })
  it('RSM 605 / IDWeek 2228: the "from" is the paid (non-member) rate, the free member rate goes in the caption', () => {
    expect(gradePriceFrom('Registrar', tiersOf(605))).toMatchObject({ min: 102, memberFree: true, memberMin: 0, nonMemberMin: 102 })
    expect(gradePriceFrom('Medical Student', tiersOf(605))).toMatchObject({ min: 30, memberFree: true, memberMin: 0, nonMemberMin: 30 })
    expect(gradePriceFrom('Medical Student', tiersOf(2228))).toMatchObject({ min: 50, max: 50, memberFree: true, nonMemberMin: 50 })
  })
  it('a free non-member rate next to paid ones: "from" the lowest paid rate + "Some tickets free" (RSM 4035 free day 2)', () => {
    const gp = gradePriceFrom('Registrar', tiersOf(4035))!
    expect(gp.min).toBeGreaterThan(0)
    expect(gp).toMatchObject({ min: 149, max: 249, someFree: true })
  })
  it('free for everyone (non-member rates too) still reads free', () => {
    expect(gradePriceFrom('Registrar', [{ tier_label: 'Non-Member · Resident Doctor', price_gbp: 0, currency: 'GBP' }]))
      .toMatchObject({ min: 0, max: 0, memberMin: null, nonMemberMin: null })
  })
})

describe('no grade, "Other": nothing changes', () => {
  it('matches nothing and prices nothing on every fixture event', () => {
    for (const id of new Set(ROWS.map((r) => r.conference_id))) {
      for (const g of [null, undefined, 'Other', 'Head of Department']) {
        expect(matchEventTiers(g, tiersOf(id)).size).toBe(0)
        expect(gradePriceFrom(g, tiersOf(id))).toBeNull()
      }
    }
  })
  it('every real grade is still exercised by the fixture', () => {
    expect(REAL.filter((g) => [...new Set(ROWS.map((r) => r.conference_id))].some((id) => matched(id, g).length > 0)).length).toBeGreaterThanOrEqual(8)
  })
})

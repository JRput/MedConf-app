// E2-FX2: second blind re-verification of Brief E §2 "Your price" — each item checked on its exact live labels.
// Fixture fixtures/grade_fx2_live_events.json = every live tier (label, amount, currency — public event facts only) of
// the 13 events named, from the re-verifier's 6,312-tier live sample (2026-12-14).
import { describe, it, expect } from 'vitest'
import live from './fixtures/grade_fx2_live_events.json'
import { analyseTierLabel, gradePriceFrom, isConditionalRate, isIncomeRestricted, matchEventTiers, type Grade } from '@/lib/grade-pricing'
import { gradePriceCaption, gradePriceNote } from '@/components/domain/PriceLabel'

interface LiveRow { conference_id: number; source_id: number; currency: string; price: number | null; label: string }
const ROWS = live as LiveRow[]
const tiersOf = (id: number) => {
  const rows = ROWS.filter((r) => r.conference_id === id).map((r) => ({ tier_label: r.label, price_gbp: r.price, currency: r.currency }))
  expect(rows.length, `fixture holds event ${id}`).toBeGreaterThan(0)
  return rows
}
const matched = (id: number, grade: Grade) => {
  const tiers = tiersOf(id)
  return [...new Set([...matchEventTiers(grade, tiers).keys()].map((i) => tiers[i].tier_label))].sort()
}
const grades = (label: string) => Object.keys(analyseTierLabel(label).grades).sort()
const TRAINING: Grade[] = ['Foundation Doctor', 'Core Trainee', 'Registrar']

describe('HIGH-1 — conditional rates (participant, same institution, "& current … participant") are not the user\'s price', () => {
  it('ESICM 2765: the "& Current Datathon Participant" rates are conditional; Nurse / AHP "from" is the plain member €150', () => {
    for (const label of [
      'ESICM Member N&AHP (2027 membership required) & Current Datathon Participant',
      'ESICM Member (2027 membership required) & Current Datathon Participant',
      'NON-Member & Current Datathon Participant',
    ]) expect(isConditionalRate(label), label).toBe(true)
    expect(isConditionalRate('ESICM Member N&AHP (2027 membership required)')).toBe(false)
    expect(matched(2765, 'Nurse')).toEqual(['ESICM Member N&AHP (2027 membership required)'])
    expect(gradePriceFrom('Nurse', tiersOf(2765))).toMatchObject({ min: 150, max: 150, currency: 'EUR' })
    expect(gradePriceFrom('Allied Health', tiersOf(2765))).toMatchObject({ min: 150, max: 150 })
  })
  it('ACEP 4068 / 4069 / 4199: "Non-Member Physician Same Institution" is conditional; Consultant / GP "from" is $1,095', () => {
    expect(isConditionalRate('Coding Course ONLY · Non-Member Physician Same Institution')).toBe(true)
    expect(isConditionalRate('Coding Course ONLY · ACEP Member Same Institution')).toBe(true)
    expect(isConditionalRate('Coding Course ONLY · Non-Member Physician')).toBe(false)
    for (const id of [4068, 4069, 4199]) {
      for (const g of ['Consultant', 'GP'] as const) {
        expect(matched(id, g).some((l) => /Same Institution/.test(l)), `${id} ${g}`).toBe(false)
        expect(gradePriceFrom(g, tiersOf(id)), `${id} ${g}`).toMatchObject({ min: 1095, currency: 'USD' })
      }
    }
  })
  it('other conditions: second / additional registrant, group rates; a plain "Full Participants" or "Additional special fees" is not', () => {
    for (const label of ['Second registrant · Trainee', 'Additional delegate · Consultant', 'Group booking · Nurse', 'Groups of 5 · Trainee', 'Trainee + returning attendee'])
      expect(isConditionalRate(label), label).toBe(true)
    for (const label of ['Registration · Full Participants - ESPID Member (in-person)', 'Registration · Additional special fees - In training', 'Trainee and Allied members'])
      expect(isConditionalRate(label), label).toBe(false)
  })
})

describe('HIGH-2 — an unbracketed "… Only" over two families matches nothing (BSFPS 4363)', () => {
  it('"Member - SFO Student Foundation Doctors Only" and the non-member variant: nothing', () => {
    for (const label of [
      'Registration · Member - SFO Student Foundation Doctors Only · Advance booking',
      'Registration · Non Member - SFO Student Foundation Doctors Only · Late booking',
    ]) {
      expect(grades(label), label).toEqual([])
      expect(analyseTierLabel(label).blocked).toBe('only-ambiguous')
    }
  })
  it('"SFO MEDICAL STUDENTS Only" (one family) still matches Medical Student; on the event no FY price is shown', () => {
    expect(grades('Registration · Member - SFO MEDICAL STUDENTS Only · Advance booking')).toEqual(['Medical Student'])
    expect(matched(4363, 'Medical Student').every((l) => /MEDICAL STUDENTS Only/.test(l))).toBe(true)
    expect(matched(4363, 'Foundation Doctor')).toEqual([])
    expect(gradePriceFrom('Medical Student', tiersOf(4363))).toMatchObject({ min: 50, max: 70 })
  })
  it('siblings with the bracketed form keep their single grade: BSO 4365 / BRS 4368 "SFO (Foundation Doctors only)"', () => {
    expect(matched(4365, 'Foundation Doctor')).toEqual([
      'Registration · SFO (Foundation Doctors only) Member Delegate fee · Advance booking',
      'Registration · SFO (Foundation Doctors only) Member Delegate fee · Late booking',
      'Registration · SFO (Foundation Doctors only) Non-Member Delegate fee · Advance booking',
      'Registration · SFO (Foundation Doctors only) Non-Member Delegate fee · Late booking',
    ])
    expect(matched(4365, 'Medical Student')).toEqual([])
    expect(matched(4368, 'Foundation Doctor').every((l) => /Foundation Doctors Only/i.test(l))).toBe(true)
  })
})

describe('MED-1 — a member-only "from" with no non-member rate for the grade says "Member rate"', () => {
  it('RCPCH 1892: "£120 for Registrar" with "Member rate"', () => {
    const gp = gradePriceFrom('Registrar', tiersOf(1892))!
    expect(gp).toMatchObject({ min: 120, memberRate: true })
    expect(gradePriceCaption(gp)).toBe('Member rate')
    expect(gradePriceNote(gp)).toBe('Member rate (no non-member rate listed for this grade)')
  })
  it('Euroanaesthesia 3006: "€255 for Registrar" with "Member rate"', () => {
    expect(gradePriceFrom('Registrar', tiersOf(3006))).toMatchObject({ min: 255, currency: 'EUR', memberRate: true })
  })
  it('not when a non-member rate matched ("show both" instead), nor for unlabelled rates', () => {
    expect(gradePriceFrom('Registrar', [
      { tier_label: 'Member · Trainee', price_gbp: 150, currency: 'GBP' },
      { tier_label: 'Non-member · Trainee', price_gbp: 250, currency: 'GBP' },
    ])).toMatchObject({ memberMin: 150, nonMemberMin: 250 })
    expect(gradePriceFrom('Registrar', [{ tier_label: 'Trainee', price_gbp: 150, currency: 'GBP' }])?.memberRate).toBeUndefined()
    // "Non-EAU Member" / "Non ACNAP Members" (one society word between) are non-member rates.
    expect(gradePriceFrom('Registrar', [
      { tier_label: 'Registration · Resident · EAU Member', price_gbp: 330, currency: 'EUR' },
      { tier_label: 'Registration · Resident · Non-EAU Member', price_gbp: 500, currency: 'EUR' },
    ])).toMatchObject({ memberMin: 330, nonMemberMin: 500 })
  })
})

describe('MED-2 — a bare stage in brackets counts only under a generic trainee / resident head', () => {
  it('probes match nothing', () => {
    for (const label of ['Registration (Core)', 'Fee (Higher)', 'Day ticket (Foundation)', 'Workshop (CT)', 'Workshop (ST)', 'Course (FY)'])
      expect(grades(label), label).toEqual([])
  })
  it('under a resident / trainee head they still narrow', () => {
    expect(grades('Resident Doctor (CT)/Subsidised/Retired')).toEqual(['Core Trainee'])
    expect(grades('Trainee (Higher)')).toEqual(['Registrar'])
    expect(grades('Trainees (FY)')).toEqual(['Foundation Doctor'])
  })
})

describe('MED-3 — conditional rates are not badged either (foreman decision)', () => {
  it('RCEM 599 "Abstract presenter" rows: no badge for any grade', () => {
    for (const g of ['Medical Student', 'Foundation Doctor', 'Core Trainee', 'Registrar', 'Consultant', 'Nurse', 'Allied Health'] as const)
      expect(matched(599, g).some((l) => /^Abstract presenter/.test(l)), g).toBe(false)
    expect(matched(599, 'Registrar').length).toBeGreaterThan(0)
  })
  it('VITALS 3228 accepted-abstract rows and PCR Tokyo 3412 presenter rows: no badge', () => {
    for (const g of ['Registrar', 'Consultant', 'Allied Health'] as const) expect(matched(3228, g).some((l) => /Accepted Abstract/.test(l)), g).toBe(false)
    expect(matched(3412, 'Consultant')).toEqual(['Registration · Physicians · Early'])
  })
})

describe('LOW', () => {
  it('a stage mention needs a stage word, not bare "core" / "specialty" / "higher"', () => {
    const tiers = [
      { tier_label: 'Foundation doctor', price_gbp: 50, currency: 'GBP' },
      { tier_label: 'Core trainee', price_gbp: 80, currency: 'GBP' },
      { tier_label: 'Trainee · Higher course day', price_gbp: 120, currency: 'GBP' },
      { tier_label: 'Trainee · Specialty session', price_gbp: 120, currency: 'GBP' },
      { tier_label: 'Trainee · Core skills', price_gbp: 120, currency: 'GBP' },
    ]
    expect([...matchEventTiers('Registrar', tiers).keys()]).toEqual([])
    expect([...matchEventTiers('Core Trainee', tiers).keys()]).toEqual([1])
    // A real stage word in a generic tier still counts ("incl FY, IMT, STR").
    const rcp = [
      { tier_label: 'RCP subscribing members · FY doctors / med students', price_gbp: 75, currency: 'GBP' },
      { tier_label: 'RCP subscribing members · Resident doctors IMT/STR', price_gbp: 75, currency: 'GBP' },
      { tier_label: 'Standard non-member rate resident doctors (incl med students, FY, IMT, STR)', price_gbp: 185, currency: 'GBP' },
    ]
    for (const g of TRAINING) expect(matchEventTiers(g, rcp).has(2), g).toBe(true)
  })
  it('"(Non-UK only)" / "outside the UK" are another population; "(UK only)" is not', () => {
    expect(isIncomeRestricted('Trainee (Non-UK only)')).toBe(true)
    expect(isIncomeRestricted('Trainees working outside the UK')).toBe(true)
    expect(isIncomeRestricted('Trainee (UK only)')).toBe(false)
    expect(matchEventTiers('Registrar', [{ tier_label: 'Trainee (Non-UK only)', price_gbp: 50, currency: 'GBP' }]).size).toBe(0)
    expect(matchEventTiers('Registrar', [{ tier_label: 'Trainee (UK only)', price_gbp: 50, currency: 'GBP' }]).size).toBe(1)
  })
  it('young / age-limited sub-rates match nothing (ECR 3008 "Young Trainee", BSO 4365 "Young Consultant")', () => {
    for (const label of [
      'Registration · Young Trainee Member · Opening Fee',
      'Registration · Young Consultant Member Delegate fee · Advance booking',
      'Registration Categories & Prices · Member young physician/scientist 1',
      'Junior trainee (under 35)',
      'Trainee (35 or younger)',
    ]) expect(grades(label), label).toEqual([])
    for (const g of TRAINING) expect(matched(3008, g), g).toEqual([])
    expect(matched(4365, 'Consultant').some((l) => /Young/.test(l))).toBe(false)
    expect(matched(4365, 'Consultant').length).toBeGreaterThan(0)
  })
})

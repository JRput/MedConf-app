// UX Brief E §2 (E2.1 / E2.2): grade → tier-label matcher. Precision over coverage ("when unsure, match nothing").
// Fixtures (public event facts only: conference id, society, currency, price, label):
//   fixtures/grade_cases.json        103 judged cases (62 real with conference_id, 41 synthetic) — every one must pass
//     (E2-FX1 turned ESPID 3036 "Trainee (Students/Fellows/Nurses)" / trainee from true to false — review H2/H4)
//   fixtures/tier_labels_sample.json 1,427 tier rows / 1,364 distinct labels / 393 events / 122 societies
//     (E2-FX1 added EuroPCR 3493's live "Registration · Physicians · Late" row: the bare "Fellows" rule now needs a
//     clinical grade among the event's other tiers, and the sample had only the Fellows rows of that event)
import { describe, it, expect } from 'vitest'
import cases from './fixtures/grade_cases.json'
import sample from './fixtures/tier_labels_sample.json'
import {
  GRADE_VALUES,
  POSITIVE_TOKENS,
  analyseTierLabel,
  gradeFamily,
  gradePriceFrom,
  matchEventTiers,
  matchTierLabel,
  matchesFamily,
  toGrade,
  type Grade,
  type GradeFamily,
} from '@/lib/grade-pricing'
import { GRADES } from '@/components/account/GradeSelect'

interface Case { label: string; grade: GradeFamily; expected: boolean; why: string; conference_id: number | null; real: boolean }
interface Row { conference_id: number; society: string; currency: string; price: number; label: string }

const CASES = cases as Case[]
const SAMPLE = sample as Row[]
const byEvent = new Map<number, Row[]>()
for (const r of SAMPLE) {
  const list = byEvent.get(r.conference_id)
  if (list) list.push(r)
  else byEvent.set(r.conference_id, [r])
}

describe('grade values', () => {
  it('match the profile grade list (GradeSelect.tsx) exactly', () => {
    expect([...GRADE_VALUES]).toEqual([...GRADES])
  })
  it('"Other" and unknown values never match', () => {
    for (const label of ['Trainee', 'Consultant', 'Medical Student', 'Nurse', 'Other']) {
      expect(matchTierLabel('Other', label).match).toBe(false)
      expect(matchTierLabel('Head of Department', label).match).toBe(false)
      expect(matchTierLabel(null, label).match).toBe(false)
    }
    expect(toGrade('Other')).toBe('Other')
    expect(toGrade('registrar')).toBe(null)
    expect(gradeFamily('Other')).toBe(null)
  })
})

describe('E2.1 — all 103 judged cases', () => {
  it('fixture holds 103 cases', () => {
    expect(CASES).toHaveLength(103)
  })
  for (const c of CASES) {
    const name = `${c.expected ? 'MATCH' : 'no   '} ${c.grade.padEnd(10)} ${c.conference_id ?? 'synthetic'} | ${c.label}`
    it(name, () => {
      // Judged on its own …
      expect(matchesFamily(c.label, c.grade)).toBe(c.expected)
      // … and inside its event (the production path: every tier of the event is the context).
      const siblings = c.conference_id ? (byEvent.get(c.conference_id) ?? []).map((r) => r.label) : []
      expect(matchesFamily(c.label, c.grade, { eventLabels: [...siblings, c.label] })).toBe(c.expected)
    })
  }
})

describe('E2.1 — tricky real labels (grade level)', () => {
  const T = (grade: Grade, label: string, expected: boolean, token?: string) => ({ grade, label, expected, token })
  const tricky = [
    // Negations and non-ticket audiences.
    T('Consultant', 'Non-consultants · BSH members', false), // BSH 2507
    T('Consultant', 'In-person · Non-Physician (Member) · Early bird', false), // ADA 4357
    T('Consultant', 'IN-PERSON Physicians/Industry', false), // 2576
    T('Consultant', 'Members · Level 1: consultant, allied specialty consultant and pharma representative · ex VAT', false), // BSR
    T('Consultant', 'Coding Course ONLY · Billing/Coding/Consultant', false),
    T('Registrar', 'Registration · Special Fees - Local residents · Early Fee', false), // ESC 1789
    T('Registrar', 'AAOS Course Registration Fees · Resident, Post-Residency in Fellowship, U.S. Military', false), // AAOS 4587
    T('Medical Student', 'Non-member all grades except student / retired £280', false), // RCEM 3606
    T('Medical Student', 'Registration · Member Doctor of Philosophy (PhD) Student/Candidate · Onsite (Sep 19 - Nov 30)', false),
    T('Medical Student', 'Member · RSM Student · Lunch (optional)', false), // an extra, not the ticket
    // Fellow as a membership class.
    T('Fellow', 'Member · RSM Retired Fellow · Meeting', false), // RSM 1048
    T('Fellow', 'RCPE Fellow/ RCPE Member', false), // RCPE 1863
    T('Fellow', 'Non-Member: Consultant, Fellows, SAS and Specialist Doctors', false), // RCR 3558
    T('Fellow', 'Course price · Member/Fellow', false),
    // Run-together / mixed.
    T('Nurse', 'Student and Foundation Doctor Associate Fee Allied Healthcare Professional Fee (whole conference)', false), // RCPsych 4580
    T('Registrar', 'EADV Student MemberEADV Resident MemberEADV Nurse Member · MID Rate', false), // 3 families run together
    T('GP', 'Members · Level 2: rheumatology specialty trainee, GP and specialty doctor · ex VAT', false), // BSR 3543
    T('Allied Health', 'Registration fees · Allied professional / student Member of ESHRE · Standard rate as of 31 August', false), // 4235
    // Positives with the quoted words.
    T('Registrar', 'ABS Conference Registration rates · Member lower – Trainees (ST1 – 8), Non- Deanery Trainees or retired · Standard rate', true, 'ST1 – 8'),
    T('Core Trainee', 'ABS Conference Registration rates · Member lower – Trainees (ST1 – 8), Non- Deanery Trainees or retired · Standard rate', false), // ST1-8 narrows to Registrar
    T('Foundation Doctor', 'ABS Conference Registration rates · Undergraduate Medical Student or Foundation Year Trainees (FY1 – FY2) · Early rate', true, 'Foundation Year Trainees'),
    T('Registrar', 'ABS Conference Registration rates · Undergraduate Medical Student or Foundation Year Trainees (FY1 – FY2) · Early rate', false),
    T('Core Trainee', 'Day 1 Registration · Member: Core Trainee', true, 'Core Trainee'),
    T('Foundation Doctor', 'Day 1 Registration · Member: Core Trainee', false),
    T('Registrar', 'Registration · Non-member trainee / SAS / SpR · Standard rate', true),
    T('Foundation Doctor', 'RCP subscribing members · FY doctors / med students', true, 'FY doctors'),
    T('Medical Student', 'RCP subscribing members · FY doctors / med students', true, 'med students'),
    T('Nurse', 'Registration · Nurses and Allied Professionals / Fellows · Late', true, 'Nurses'), // PCR 3410
    T('Allied Health', 'Registration · Nurses and Allied Professionals / Fellows · Late', false), // "allied professional" is loose
    T('Fellow', 'Registration · Fellows · Late', true, 'Fellows'), // PCR 3493 (no membership classes in the event)
    T('Consultant', 'Registration · GP Registrar · Early', false),
    T('GP', 'Non-Member · Consultant / GP / SAS Doctors · Day 1 (early bird until 28 Dec 2026)', true, 'GP'),
    T('Consultant', 'Non-Member · Consultant / GP / SAS Doctors · Day 1 (early bird until 28 Dec 2026)', true, 'Consultant'),
    T('Registrar', 'Member · RSM Resident Doctor · Meeting', true, 'Resident Doctor'),
    T('Medical Student', 'Medical student, Foundation Doctor, patient and carer rate', true, 'Medical student'),
    T('Nurse', 'Registration · Trainee (Students/Fellows/Nurses) (in-person) · Until 11/05/2027', false),
    // E2-FX1 (blind review H2/H4): the bracket names students / fellows / nurses, not training doctors → nothing (was true).
    T('Registrar', 'Registration · Trainee (Students/Fellows/Nurses) (in-person) · Until 11/05/2027', false),
    T('GP', 'Registration · Physicians · Late', true, 'Physicians'),
    T('Consultant', 'Physicians – Main Course only · Early Fee', true, 'Physicians'),
    T('Nurse', 'Onsite · Midwife / Nurse', true, 'Midwife'),
  ]
  it('has at least 10 tricky real labels', () => {
    expect(tricky.length).toBeGreaterThanOrEqual(10)
  })
  for (const t of tricky) {
    it(`${t.expected ? 'MATCH' : 'no   '} ${t.grade} | ${t.label}`, () => {
      const m = matchTierLabel(t.grade, t.label)
      expect(m.match).toBe(t.expected)
      if (t.expected && t.token && m.match) {
        expect(m.token).toBe(t.token)
        expect(m.reason).toBe(`Matched because the ticket says “${t.token}”.`)
      }
    })
  }
})

describe('E2.2 — no highlight when ambiguous', () => {
  it('words that are not grade signals never match any grade', () => {
    for (const label of [
      'Full Conference £153',
      'Registration · Individual · Standard',
      'Registration · Doctor · Standard',
      'Senior Doctor Day Rate £370',
      'Early Career, Retired, or Emeritus (Member Only)',
      'Standard Fee (all non-RCPE Members)',
      'General Attendees · Healthcare Clinicians · Early rate',
      'Member · Associate Member · In-Person · After February 12',
      'Registration · Registration desk fee',
      'Registration · GPS navigation workshop',
    ]) {
      expect(Object.keys(analyseTierLabel(label).grades), label).toEqual([])
    }
  })
  it('bare "Fellow" is a membership class when the event lists membership classes (ACOG 2994, RCSEng 537, BCS 3765)', () => {
    for (const id of [2994, 537, 3765]) {
      const tiers = byEvent.get(id)!.map((r) => ({ tier_label: r.label, price_gbp: r.price, currency: r.currency }))
      const fellowRows = [...matchEventTiers('Fellow', tiers).keys()].map((i) => tiers[i].tier_label)
      expect(fellowRows, String(id)).toEqual([])
    }
    // At EuroPCR (3493) the "Fellows" tier stands alone: it matches.
    const pcr = byEvent.get(3493)!.map((r) => ({ tier_label: r.label, price_gbp: r.price, currency: r.currency }))
    expect(matchEventTiers('Fellow', pcr).size).toBe(2)
  })
})

describe('gradePriceFrom (directory "from £X for <grade>")', () => {
  const tiers = [
    { tier_label: 'Member · Trainee · Early', price_gbp: 150, currency: 'GBP' },
    { tier_label: 'Non-member · Trainee · Early', price_gbp: 250, currency: 'GBP' },
    { tier_label: 'Member · Consultant · Early', price_gbp: 400, currency: 'GBP' },
    { tier_label: 'Trainee course, on request', price_gbp: 20, currency: 'GBP' },
  ]
  it('takes the lowest matching tier, skips on-request tiers, and keeps member + non-member', () => {
    expect(gradePriceFrom('Registrar', tiers)).toEqual({
      grade: 'Registrar', min: 150, max: 250, currency: 'GBP', count: 2, memberMin: 150, nonMemberMin: 250,
    })
    expect(gradePriceFrom('Consultant', tiers)).toMatchObject({ min: 400, max: 400, count: 1, memberMin: null, nonMemberMin: null })
  })
  it('no match, "Other", or mixed currencies → null', () => {
    expect(gradePriceFrom('Nurse', tiers)).toBeNull()
    expect(gradePriceFrom('Other', tiers)).toBeNull()
    expect(gradePriceFrom('Registrar', [
      { tier_label: 'Trainee', price_gbp: 100, currency: 'GBP' },
      { tier_label: 'Trainee (virtual)', price_gbp: 90, currency: 'EUR' },
    ])).toBeNull()
  })
  it('a £0 matching tier counts, like the directory view does', () => {
    expect(gradePriceFrom('Medical Student', [
      { tier_label: 'Medical Student', price_gbp: 0, currency: 'GBP' },
      { tier_label: 'Consultant', price_gbp: 300, currency: 'GBP' },
    ])).toMatchObject({ min: 0, max: 0 })
  })
})

// ---------------------------------------------------------------------------------------------------------------
// Precision report over the full sample (event context = the sampled tiers of the same event).
// ---------------------------------------------------------------------------------------------------------------
const REAL_GRADES = GRADE_VALUES.filter((g): g is Exclude<Grade, 'Other'> => g !== 'Other')
const INCOMPATIBLE: [GradeFamily, GradeFamily][] = [
  ['trainee', 'consultant'],
  ['student', 'consultant'],
]

function analyseSample() {
  const perLabel = new Map<string, Set<Grade>>()
  for (const rows of byEvent.values()) {
    const eventLabels = rows.map((r) => r.label)
    for (const r of rows) {
      const a = analyseTierLabel(r.label, { eventLabels })
      const set = perLabel.get(r.label) ?? new Set<Grade>()
      for (const g of Object.keys(a.grades) as Grade[]) set.add(g)
      perLabel.set(r.label, set)
    }
  }
  return perLabel
}

describe('precision report — 1,364 real labels', () => {
  const perLabel = analyseSample()

  it('covers the whole sample', () => {
    expect(perLabel.size).toBe(1364)
  })

  it('no label matches two incompatible grades; every match carries a positive token for its grade', () => {
    const bad: string[] = []
    for (const [label, grades] of perLabel) {
      const fams = new Set([...grades].map((g) => gradeFamily(g)!))
      for (const [a, b] of INCOMPATIBLE) if (fams.has(a) && fams.has(b)) bad.push(`incompatible ${a}+${b}: ${label}`)
      if (fams.size >= 3) bad.push(`3+ families: ${label}`)
      for (const g of grades) {
        if (g === 'Other') bad.push(`Other matched: ${label}`)
        else if (!POSITIVE_TOKENS[g].test(label)) bad.push(`${g} without a positive token: ${label}`)
      }
    }
    expect(bad).toEqual([])
  })

  it('prints matches per grade', () => {
    const counts: Record<string, number> = {}
    let any = 0
    for (const g of REAL_GRADES) counts[g] = 0
    for (const grades of perLabel.values()) {
      if (grades.size > 0) any++
      for (const g of grades) counts[g]++
    }
    const lines = REAL_GRADES.map((g) => `  ${g.padEnd(18)} ${String(counts[g]).padStart(4)}`)
    console.log(`[grade-pricing] distinct labels ${perLabel.size}; matching any grade ${any}\n${lines.join('\n')}`)
    expect(any).toBeGreaterThan(0)
    expect(any).toBeLessThan(perLabel.size * 0.4) // precision first: well under the ~36 % that carry any grade word
  })
})

// ---------------------------------------------------------------------------------------------------------------
// The 30+ event check: every tier of each event (as sampled) through the production path (matchEventTiers).
// The snapshot is the reviewed table — each highlighted row was judged defensible (MISSION_BOARD_UX_E.md, E-S2).
// ---------------------------------------------------------------------------------------------------------------
const CHECK_EVENTS = [
  977, 717, 899, 3148, 2994, 2880, 3813, 4357, 2776, 3150, 3149, 3289, 3765, 4373, 2505, 3226, 3306, 2949, 2744,
  1789, 1097, 2767, 3036, 2228, 4293, 599, 3693, 4383, 4557, 1048, 3144, 3008, 3804,
]

describe('event check — highlighted rows per grade on 33 real events', () => {
  it('covers at least 30 events across many societies', () => {
    expect(CHECK_EVENTS.length).toBeGreaterThanOrEqual(30)
    const societies = new Set(CHECK_EVENTS.map((id) => byEvent.get(id)![0].society))
    expect(societies.size).toBeGreaterThanOrEqual(25)
  })
  it('matches the reviewed table', () => {
    const table: Record<string, Record<string, string[]>> = {}
    for (const id of CHECK_EVENTS) {
      const rows = byEvent.get(id)!
      const tiers = rows.map((r) => ({ tier_label: r.label, price_gbp: r.price, currency: r.currency }))
      const perGrade: Record<string, string[]> = {}
      for (const g of REAL_GRADES) {
        const hit = [...matchEventTiers(g, tiers).keys()].map((i) => `${tiers[i].tier_label} [${tiers[i].currency} ${tiers[i].price_gbp}]`)
        if (hit.length) perGrade[g] = hit
      }
      table[`${id} ${rows[0].society} (${rows.length} tiers)`] = perGrade
    }
    expect(table).toMatchSnapshot()
  })
})

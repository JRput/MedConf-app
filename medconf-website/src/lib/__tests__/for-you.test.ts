// UX Brief E §1 — the "For you" tab rules (E1.1 filters kept, E1.2 union rule, E1.3 home ordering, E1.4 All default).
import { describe, expect, it } from 'vitest'
import vectors from './fixtures/saved-search-vectors.json'
import { parseDirectoryUrl, serializeDirectoryFilters } from '@/lib/directory-url'
import { DEFAULT_FILTERS, type DirectoryFilters } from '@/lib/directory-query'
import { directoryFilterSpec, rawSpecialtyValues, type FilterOp } from '@/lib/directory-filter-spec'
import {
  EMPTY_BASIS,
  buildForYouBasis,
  compareForYou,
  forYouBranches,
  forYouExplanation,
  forYouOrderNote,
  forYouSummary,
  homeRank,
  isBasisEmpty,
  parseDirectoryView,
  upcomingOp,
  withView,
  type ForYouBasis,
  type ForYouCandidate,
} from '@/lib/for-you'
import { NO_HOME, type HomePlace } from '@/lib/profile/home-region'
import { evalOr } from './fixtures/or-filter'

const TODAY = new Date('2026-12-14T09:00:00Z')
const QUERIES: string[] = [
  '',
  'q=asco',
  'specialty=oncology&type=conference',
  'region=London&scope=uk&price=100-300',
  'society=ESMO%2CRCP&cpd=1&abstractsOpen=1',
  'datePreset=this-month&format=online',
  'dateFrom=2027-01-01&dateTo=2027-06-30&countries=France',
  'nonclinical=1&earlybird=1&sort=price&page=3&pageSize=50',
  ...vectors.supported.map((v: { query: string }) => v.query),
  ...vectors.unsupported.map((v: { query: string }) => v.query).filter((q: string) => !q.startsWith('?')),
]

function basis(p: Partial<ForYouBasis> = {}): ForYouBasis {
  return { ...EMPTY_BASIS, ...p }
}

// ------------------------------------------------------------------------------------------------ E1.4 / E1.1

describe('view parameter (E1.4: All is the default; E1.1: switching keeps every filter)', () => {
  it('is All unless the URL says exactly view=foryou', () => {
    expect(parseDirectoryView(new URLSearchParams(''))).toBe('all')
    expect(parseDirectoryView(new URLSearchParams('specialty=oncology'))).toBe('all')
    expect(parseDirectoryView(new URLSearchParams('view=all'))).toBe('all')
    expect(parseDirectoryView(new URLSearchParams('view=FORYOU'))).toBe('all')
    expect(parseDirectoryView(new URLSearchParams('view=for-you'))).toBe('all')
    expect(parseDirectoryView(null)).toBe('all')
    expect(parseDirectoryView(new URLSearchParams('view=foryou&q=x'))).toBe('foryou')
  })

  it.each(QUERIES)('switching tabs on %j keeps every filter parameter and the filters parse identically', (qs) => {
    const original = new URLSearchParams(qs)
    const forYou = withView(original, 'foryou')
    const back = withView(forYou, 'all')
    expect(forYou.get('view')).toBe('foryou')
    expect(back.has('view')).toBe(false)
    for (const k of original.keys()) if (k !== 'view') expect(forYou.getAll(k)).toEqual(original.getAll(k))
    expect(back.toString()).toBe(new URLSearchParams([...original].filter(([k]) => k !== 'view')).toString())
    expect(parseDirectoryUrl(forYou)).toEqual(parseDirectoryUrl(original))
    expect(parseDirectoryUrl(back)).toEqual(parseDirectoryUrl(original))
  })

  it.each(QUERIES)('the All tab builds exactly the same directory query for %j with or without a view parameter', (qs) => {
    const plain = parseDirectoryUrl(qs)
    const withParam = parseDirectoryUrl(withView(new URLSearchParams(qs), 'foryou'))
    expect(directoryFilterSpec(withParam, TODAY)).toEqual(directoryFilterSpec(plain, TODAY))
    // and the directory's own URL never carries the tab, so an All link is byte-for-byte what it was
    expect(serializeDirectoryFilters(withParam).has('view')).toBe(false)
    expect(serializeDirectoryFilters(withParam).toString()).toBe(serializeDirectoryFilters(plain).toString())
  })
})

// ------------------------------------------------------------------------------------------------ basis

describe('buildForYouBasis', () => {
  it('puts the profile specialty first, drops "other", duplicates, Community and searches the alert job refuses', () => {
    const b = buildForYouBasis({
      primarySpecialty: 'oncology',
      extraSpecialties: ['cardiology', 'oncology', 'other'],
      follows: ['RCP', 'ESMO', 'RCP', 'Community', ''],
      searches: [
        { id: 's1', name: 'Good', query: 'specialty=urology' },
        { id: 's2', name: 'No filter', query: 'nonclinical=1' },
        { id: 's3', name: 'Unknown param', query: 'foo=bar' },
        { id: 's4', name: 'Bad value', query: 'format=zoom' },
      ],
      home: NO_HOME,
    })
    expect(b.specialties).toEqual(['oncology', 'cardiology'])
    expect(b.hasPrimarySpecialty).toBe(true)
    expect(b.societies).toEqual(['ESMO', 'RCP'])
    expect(b.searches.map((s) => s.id)).toEqual(['s1'])
  })

  it('is empty only with no specialty, follow or usable saved search', () => {
    expect(isBasisEmpty(EMPTY_BASIS)).toBe(true)
    expect(isBasisEmpty(basis({ societies: ['RCP'] }))).toBe(false)
    expect(isBasisEmpty(basis({ specialties: ['urology'] }))).toBe(false)
    expect(isBasisEmpty(basis({ searches: [{ id: 'x', name: 'n', query: 'q=asco' }] }))).toBe(false)
    const noPrimary = buildForYouBasis({ primarySpecialty: null, extraSpecialties: ['dermatology'], follows: [], searches: [], home: NO_HOME })
    expect(noPrimary.hasPrimarySpecialty).toBe(false)
    expect(isBasisEmpty(noPrimary)).toBe(false)
  })
})

// ------------------------------------------------------------------------------------------------ E1.2 union rule

/** A tiny evaluator for the operations the For you branches produce (the 'or' is the upcoming group; no 'fts' in these cases). */
function matches(row: Record<string, unknown>, ops: FilterOp[]): boolean {
  return ops.every((op) => {
    const v = row[op[1]]
    switch (op[0]) {
      case 'in':
        return typeof v === 'string' && op[2].includes(v)
      case 'eq':
        return v === op[2]
      case 'gte':
        return typeof v === 'string' && v >= op[2]
      case 'lte':
        return typeof v === 'string' && v <= op[2]
      case 'or':
        return evalOr(row, op[1])
      default:
        throw new Error(`evaluator does not support ${op[0]}`)
    }
  })
}

function forYouIds(rows: Record<string, unknown>[], b: ForYouBasis, f: Partial<DirectoryFilters> = {}): number[] {
  const branches = forYouBranches(b, { ...DEFAULT_FILTERS, ...f }, TODAY)
  return rows.filter((r) => branches.some((br) => matches(r, br.ops))).map((r) => r.id as number).sort((a, b) => a - b)
}

const ONC = rawSpecialtyValues(['oncology'])[0]
const CARDIO = rawSpecialtyValues(['cardiology'])[0]
const URO = rawSpecialtyValues(['urology'])[0]
const LEAD = rawSpecialtyValues(['leadership-management'])[0]
const EV = (id: number, p: Record<string, unknown>) => ({
  id,
  specialty: null,
  society: null,
  is_non_clinical: false,
  start_date: '2027-03-01',
  event_type: 'conference',
  event_format: 'in_person',
  cpd_accredited: false,
  ...p,
})

const ROWS = [
  EV(1, { specialty: ONC }), //                                    profile specialty
  EV(2, { specialty: CARDIO }), //                                 additional specialty
  EV(3, { specialty: URO, society: 'BAUS' }), //                    followed society only
  EV(4, { specialty: 'Dermatology', event_type: 'course', cpd_accredited: true }), // saved search only
  EV(5, { specialty: 'Dermatology' }), //                          matches nothing
  EV(6, { specialty: ONC, start_date: '2026-12-13' }), //          past: never
  EV(7, { specialty: ONC, start_date: null }), //                  undated: in (the All tab's upcoming group includes Date TBC)
  EV(8, { specialty: ONC, is_non_clinical: true }), //             non-clinical: hidden by default
  EV(9, { specialty: LEAD, is_non_clinical: true }), //            non-clinical leadership event
  EV(10, { specialty: ONC, start_date: '2026-12-14' }), //         starts today: upcoming
  EV(11, { society: 'BAUS', is_non_clinical: true }), //           followed society, non-clinical
  EV(12, { specialty: ONC, start_date: '2026-12-10', end_date: '2026-12-16' }), // ongoing: in
  EV(13, { specialty: ONC, start_date: '2026-12-10', end_date: '2026-12-13' }), // ended: never
  EV(14, { specialty: ONC, start_date: '2026-12-10', end_date: null }), //         started, no end: never
]
const B = basis({
  specialties: ['oncology', 'cardiology'],
  hasPrimarySpecialty: true,
  societies: ['BAUS'],
  searches: [{ id: 's1', name: 'Derm CPD courses', query: 'type=course&cpd=1' }],
})

describe('E1.2 union rule: specialty OR additional specialties OR followed societies OR any saved search', () => {
  it('returns the union, upcoming only, non-clinical excluded', () => {
    expect(forYouIds(ROWS, B)).toEqual([1, 2, 3, 4, 7, 10, 12])
  })

  it('each branch contributes on its own', () => {
    expect(forYouIds(ROWS, basis({ specialties: ['oncology'], hasPrimarySpecialty: true }))).toEqual([1, 7, 10, 12])
    expect(forYouIds(ROWS, basis({ specialties: ['cardiology'] }))).toEqual([2])
    expect(forYouIds(ROWS, basis({ societies: ['BAUS'] }))).toEqual([3])
    expect(forYouIds(ROWS, basis({ searches: B.searches }))).toEqual([4])
    expect(forYouIds(ROWS, EMPTY_BASIS)).toEqual([])
  })

  it('every directory filter still applies on top of the union (the tab keeps the filters)', () => {
    expect(forYouIds(ROWS, B, { type: ['course'] })).toEqual([4])
    expect(forYouIds(ROWS, B, { cpd: true })).toEqual([4])
    expect(forYouIds(ROWS, B, { society: ['BAUS'] })).toEqual([3])
    expect(forYouIds(ROWS, B, { specialty: ['cardiology'] })).toEqual([2])
  })

  it('non-clinical events appear when the user switched Non-clinical on', () => {
    expect(forYouIds(ROWS, B, { nonClinical: true })).toEqual([1, 2, 3, 4, 7, 8, 10, 11, 12])
  })

  it('a leadership-management user sees non-clinical events in their specialties and followed societies (as the alert does)', () => {
    const lead = basis({ specialties: ['leadership-management'], societies: ['BAUS'] })
    expect(forYouIds(ROWS, lead)).toEqual([3, 9, 11])
  })

  it('a saved search that includes non-clinical events keeps them; one that does not, hides them', () => {
    const rows = [EV(1, { specialty: LEAD, is_non_clinical: true }), EV(2, { specialty: LEAD })]
    // the directory's own Non-clinical switch also applies to a saved search
    expect(forYouIds(rows, basis({ searches: [{ id: 'b', name: 'n', query: 'specialty=leadership-management' }] }), { nonClinical: true })).toEqual([1, 2])
    expect(forYouIds(rows, basis({ searches: [{ id: 'a', name: 'n', query: 'specialty=leadership-management&nonclinical=1' }] }))).toEqual([1, 2])
    expect(forYouIds(rows, basis({ searches: [{ id: 'b', name: 'n', query: 'specialty=leadership-management' }] }))).toEqual([2])
  })

  it('each branch = the shared directory builder for the current filters + its own condition + upcoming only', () => {
    const f = { ...DEFAULT_FILTERS, type: ['conference' as const], cpd: true }
    const base = directoryFilterSpec({ ...f, nonClinical: true }, TODAY)
    const [spec, soc, saved] = forYouBranches(B, f, TODAY)
    expect(spec.kind).toBe('specialty')
    expect(spec.ops).toEqual([...base, ['in', 'specialty', rawSpecialtyValues(['oncology', 'cardiology'])], ['eq', 'is_non_clinical', false], upcomingOp('2026-12-14')])
    expect(soc.ops).toEqual([...base, ['in', 'society', ['BAUS']], ['eq', 'is_non_clinical', false], upcomingOp('2026-12-14')])
    expect(saved.kind).toBe('saved_search')
    expect(saved.id).toBe('s1')
    expect(saved.ops).toEqual([
      ...base,
      ...directoryFilterSpec({ ...parseDirectoryUrl('type=course&cpd=1'), nonClinical: true }, TODAY),
      ['eq', 'is_non_clinical', false],
      upcomingOp('2026-12-14'),
    ])
  })

  it('upcoming = the All tab group definition: start >= today OR undated OR ongoing (start < today and end >= today)', () => {
    expect(upcomingOp('2026-12-14')).toEqual(['or', 'start_date.gte.2026-12-14,start_date.is.null,and(start_date.lt.2026-12-14,end_date.gte.2026-12-14)'])
  })

  it('a saved search the alert job would refuse never widens the tab', () => {
    const b = basis({ searches: [{ id: 'x', name: 'everything', query: 'nonclinical=1' }] })
    expect(forYouBranches(b, DEFAULT_FILTERS, TODAY)).toEqual([])
  })
})

// ------------------------------------------------------------------------------------------------ E1.3 ordering

const C = (id: number, p: Partial<ForYouCandidate>): ForYouCandidate => ({ id, start_date: '2027-01-01', ...p })

describe('E1.3 home region ordering', () => {
  const rows = [
    C(1, { start_date: '2027-01-05', region: 'Scotland', place_scope: 'uk', country: 'United Kingdom' }),
    C(2, { start_date: '2027-03-01', region: 'London', place_scope: 'uk', country: 'United Kingdom' }),
    C(3, { start_date: '2027-01-02', region: null, place_scope: 'online', country: null }),
    C(4, { start_date: '2027-02-01', region: null, place_scope: 'international', country: 'France' }),
    C(5, { start_date: '2027-04-01', region: null, location_regions: ['North West', 'London'], place_scope: 'uk' }),
    C(6, { start_date: '2027-01-03', region: 'Wales', place_scope: 'uk', country: 'United Kingdom' }),
    C(7, { start_date: '2027-03-01', region: 'London', place_scope: 'uk' }),
  ]
  const order = (home: HomePlace) => [...rows].sort(compareForYou(home)).map((r) => r.id)

  it('home UK region first (including courses with a session there), then the rest of the UK, then everything else; by date within each', () => {
    expect(order({ kind: 'uk', region: 'London' })).toEqual([2, 7, 5, 6, 1, 3, 4])
  })

  it('outside the UK: the home country first, then everything else by date', () => {
    expect(order({ kind: 'abroad', country: 'France' })).toEqual([4, 3, 6, 1, 2, 7, 5])
  })

  it('no home set: by date only (ties by id)', () => {
    expect(order(NO_HOME)).toEqual([3, 6, 1, 4, 2, 7, 5])
  })

  it('ranks', () => {
    expect(homeRank(rows[1], { kind: 'uk', region: 'London' })).toBe(0)
    expect(homeRank(rows[0], { kind: 'uk', region: 'London' })).toBe(1)
    expect(homeRank(rows[2], { kind: 'uk', region: 'London' })).toBe(2)
    expect(homeRank(rows[3], { kind: 'abroad', country: 'France' })).toBe(0)
    expect(homeRank(rows[0], NO_HOME)).toBe(0)
  })
})

// ------------------------------------------------------------------------------------------------ explanation

describe('explanation line', () => {
  it('names the specialties and counts follows and searches', () => {
    expect(forYouExplanation(forYouSummary(basis({ specialties: ['oncology'], hasPrimarySpecialty: true, societies: ['A', 'B'] })))).toBe(
      'Based on Oncology and 2 followed societies'
    )
    expect(
      forYouExplanation(
        forYouSummary(basis({ specialties: ['oncology', 'cardiology'], societies: ['A'], searches: [{ id: 'x', name: 'n', query: 'q=a' }] }))
      )
    ).toBe('Based on Oncology, Cardiology, 1 followed society and 1 saved search')
    expect(forYouExplanation(forYouSummary(basis({ searches: [{ id: 'x', name: 'n', query: 'q=a' }, { id: 'y', name: 'm', query: 'q=b' }] })))).toBe(
      'Based on 2 saved searches'
    )
    expect(forYouExplanation(forYouSummary(EMPTY_BASIS))).toBeNull()
  })

  it('says which place comes first', () => {
    expect(forYouOrderNote(forYouSummary(basis({ home: { kind: 'uk', region: 'North West' } })))).toBe('Events in North West first, then the rest of the UK')
    expect(forYouOrderNote(forYouSummary(basis({ home: { kind: 'abroad', country: 'Ireland' } })))).toBe('Events in Ireland first')
    expect(forYouOrderNote(forYouSummary(EMPTY_BASIS))).toBeNull()
  })

  it('the summary carries no ids or queries', () => {
    const s = forYouSummary(B)
    expect(JSON.stringify(s)).not.toMatch(/s1|type=course|BAUS/)
  })
})

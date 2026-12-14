// UX Brief E §1 — optional home region / country and additional specialties on the profile.
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import {
  COUNTRIES_OUTSIDE_UK,
  EXTRA_SPECIALTY_LIMIT_MESSAGE,
  INTERESTS_INVALID,
  INTERESTS_SAVE_ERROR,
  INTERESTS_UNAVAILABLE,
  NO_HOME,
  cleanExtraSpecialties,
  extraSpecialtiesColumn,
  extraSpecialtyOptions,
  homePlaceFromRow,
  homePlaceLabel,
  homePlaceToColumns,
  interestsErrorMessage,
  loadInterests,
  profileSpecialtySlug,
  saveHomePlace,
  saveInterests,
} from '@/lib/profile/home-region'
import { UK_REGIONS } from '@/lib/taxonomy/regions'

const MIGRATION = resolve(__dirname, '../../../../supabase/migrations/20261214000001_profile_home_region.sql')

describe('home place', () => {
  it('reads canonical values only; both set or unknown reads as not set', () => {
    expect(homePlaceFromRow({ home_region: 'London', home_country: null })).toEqual({ kind: 'uk', region: 'London' })
    expect(homePlaceFromRow({ home_region: null, home_country: 'France' })).toEqual({ kind: 'abroad', country: 'France' })
    expect(homePlaceFromRow({ home_region: 'London', home_country: 'France' })).toEqual(NO_HOME)
    expect(homePlaceFromRow({ home_region: 'london' })).toEqual(NO_HOME)
    expect(homePlaceFromRow({ home_country: 'United Kingdom' })).toEqual(NO_HOME)
    expect(homePlaceFromRow({ home_country: 'Narnia' })).toEqual(NO_HOME)
    expect(homePlaceFromRow(null)).toEqual(NO_HOME)
    expect(homePlaceFromRow({})).toEqual(NO_HOME) // columns not deployed yet
  })

  it('writes exactly one of the two columns', () => {
    expect(homePlaceToColumns({ kind: 'uk', region: 'Wales' })).toEqual({ home_region: 'Wales', home_country: null })
    expect(homePlaceToColumns({ kind: 'abroad', country: 'Spain' })).toEqual({ home_region: null, home_country: 'Spain' })
    expect(homePlaceToColumns(NO_HOME)).toEqual({ home_region: null, home_country: null })
  })

  it('labels', () => {
    expect(homePlaceLabel({ kind: 'uk', region: 'Scotland' })).toBe('UK — Scotland')
    expect(homePlaceLabel({ kind: 'abroad', country: 'India' })).toBe('Outside the UK — India')
    expect(homePlaceLabel(NO_HOME)).toBeNull()
  })

  it('offers every country except the United Kingdom', () => {
    expect(COUNTRIES_OUTSIDE_UK).not.toContain('United Kingdom')
    expect(COUNTRIES_OUTSIDE_UK).toContain('Ireland')
  })

  it('the database CHECK lists exactly the canonical UK regions (vocabulary drift guard)', () => {
    const sql = readFileSync(MIGRATION, 'utf8')
    const block = sql.slice(sql.indexOf('user_profiles_home_region_check\n'), sql.indexOf('user_profiles_home_country_check'))
    const listed = [...block.matchAll(/'([^']+)'/g)].map((m) => m[1])
    expect(listed).toEqual([...UK_REGIONS])
  })
})

describe('additional specialties', () => {
  it('keeps known parent slugs only, never "other" or the main specialty, no duplicates, at most 3', () => {
    expect(cleanExtraSpecialties(['cardiology', 'other', 'nonsense', 'cardiology', 'urology', 'oncology', 'dermatology', 'ophthalmology'], 'oncology')).toEqual([
      'cardiology',
      'urology',
      'dermatology',
    ])
    expect(cleanExtraSpecialties(null)).toEqual([])
    expect(cleanExtraSpecialties('cardiology')).toEqual([])
    // a legacy raw label as the main specialty is still recognised
    expect(cleanExtraSpecialties(['oncology', 'urology'], 'Clinical Oncology')).toEqual(['urology'])
    expect(extraSpecialtiesColumn([])).toBeNull()
    expect(extraSpecialtiesColumn(['urology'])).toEqual(['urology'])
  })

  it('reads the main specialty as a slug (slug or legacy label); other and unknown read as none', () => {
    expect(profileSpecialtySlug('oncology')).toBe('oncology')
    expect(profileSpecialtySlug('Clinical Oncology')).toBe('oncology')
    expect(profileSpecialtySlug('other')).toBeNull()
    expect(profileSpecialtySlug('Underwater basket weaving')).toBeNull()
    expect(profileSpecialtySlug(null)).toBeNull()
  })

  it('picker options exclude Other, the main specialty and those already chosen', () => {
    const opts = extraSpecialtyOptions(['cardiology'], 'oncology').map((o) => o.slug)
    expect(opts).not.toContain('other')
    expect(opts).not.toContain('oncology')
    expect(opts).not.toContain('cardiology')
    expect(opts).toContain('urology')
  })

  it('friendly limit message', () => {
    expect(EXTRA_SPECIALTY_LIMIT_MESSAGE).toBe('You can add up to 3 more specialties — remove one to add another.')
  })
})

type Captured = { table?: string; payload?: unknown; filters: unknown[][]; select?: string }
function fake(result: { data?: unknown; error?: { code?: string; message?: string } | null }) {
  const cap: Captured = { filters: [] }
  const q = {
    select(c: string) {
      cap.select = c
      return q
    },
    update(p: unknown) {
      cap.payload = p
      return q
    },
    eq(c: string, v: unknown) {
      cap.filters.push([c, v])
      return q
    },
    maybeSingle() {
      return q
    },
    then(res: (v: unknown) => unknown) {
      return Promise.resolve({ data: result.data ?? null, error: result.error ?? null }).then(res)
    },
  }
  return { client: { from: (t: string) => ((cap.table = t), q) }, cap }
}

describe('data access', () => {
  it('saves home + additional specialties in their own update of the owner row', async () => {
    const { client, cap } = fake({})
    const r = await saveInterests(client, 'u1', { home: { kind: 'uk', region: 'London' }, extraSpecialties: ['urology', 'oncology'] }, 'oncology')
    expect(r.error).toBeNull()
    expect(cap.table).toBe('user_profiles')
    expect(cap.payload).toEqual({ home_region: 'London', home_country: null, extra_specialties: ['urology'] })
    expect(cap.filters).toEqual([['id', 'u1']])
  })

  it('onboarding writes the two home columns only', async () => {
    const { client, cap } = fake({})
    await saveHomePlace(client, 'u1', { kind: 'abroad', country: 'Ireland' })
    expect(cap.payload).toEqual({ home_region: null, home_country: 'Ireland' })
  })

  it('refuses more than 3 before writing', async () => {
    const { client, cap } = fake({})
    const r = await saveInterests(client, 'u1', { home: NO_HOME, extraSpecialties: ['a', 'b', 'c', 'd'] }, null)
    expect(r.error).toBe(EXTRA_SPECIALTY_LIMIT_MESSAGE)
    expect(cap.payload).toBeUndefined()
  })

  it('maps errors to friendly copy, never the raw message', async () => {
    expect(interestsErrorMessage({ code: 'PGRST204', message: 'column x' })).toBe(INTERESTS_UNAVAILABLE)
    expect(interestsErrorMessage({ code: '42703' })).toBe(INTERESTS_UNAVAILABLE)
    expect(interestsErrorMessage({ code: '23514', message: 'violates check' })).toBe(INTERESTS_INVALID)
    expect(interestsErrorMessage({ code: 'XX000', message: 'secret detail' })).toBe(INTERESTS_SAVE_ERROR)
    const { client } = fake({ error: { code: '42703', message: 'column user_profiles.home_region does not exist' } })
    expect(await loadInterests(client, 'u1')).toEqual({ data: null, error: INTERESTS_UNAVAILABLE })
  })

  it('loads and cleans', async () => {
    const { client, cap } = fake({ data: { specialty: 'oncology', home_region: null, home_country: 'France', extra_specialties: ['oncology', 'urology'] } })
    const r = await loadInterests(client, 'u1')
    expect(r).toEqual({ data: { home: { kind: 'abroad', country: 'France' }, extraSpecialties: ['urology'] }, error: null })
    expect(cap.select).toBe('specialty, home_region, home_country, extra_specialties')
  })
})

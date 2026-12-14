// UX Brief E §1 — the For you query: several branch queries merged by id, ordered, paged exactly, bounded.
import { describe, expect, it } from 'vitest'
import type { SupabaseClient } from '@supabase/supabase-js'
import { CANDIDATE_CAP, CANDIDATE_PAGE, loadForYouBasis, queryForYou, ForYouProfileError } from '@/lib/for-you-query'
import { EMPTY_BASIS, type ForYouBasis } from '@/lib/for-you'
import { evalOr } from './fixtures/or-filter'
import { rawSpecialtyValues } from '@/lib/directory-filter-spec'

const TODAY = new Date('2026-12-14T09:00:00Z')

type Row = Record<string, unknown>
type Call = { table: string; select: string; filters: unknown[][]; range?: [number, number] }

/** In-memory PostgREST stand-in for the operations the For you query sends. */
function fakeClient(tables: Record<string, Row[] | Error>) {
  const calls: Call[] = []
  function builder(table: string) {
    const call: Call = { table, select: '*', filters: [] }
    let orders: [string, boolean][] = []
    let single = false
    const run = () => {
      calls.push(call)
      const src = tables[table]
      if (src instanceof Error) return { data: null, error: { code: (src as Error & { code?: string }).code ?? 'XX', message: src.message } }
      let rows = (src ?? []).filter((r) =>
        call.filters.every(([op, col, val]) => {
          const v = r[col as string]
          if (op === 'eq') return v === val
          if (op === 'in') return (val as unknown[]).includes(v)
          if (op === 'gte') return typeof v === 'string' && v >= (val as string)
          if (op === 'lte') return typeof v === 'string' && v <= (val as string)
          if (op === 'or') return evalOr(r, col as string)
          throw new Error(`fake does not support ${op}`)
        })
      )
      for (const [col, asc] of [...orders].reverse()) {
        rows = [...rows].sort((a, b) => {
          const x = a[col] as string | number
          const y = b[col] as string | number
          return x === y ? 0 : (x < y ? -1 : 1) * (asc ? 1 : -1)
        })
      }
      if (call.range) rows = rows.slice(call.range[0], call.range[1] + 1)
      if (single) return { data: rows[0] ?? null, error: null }
      return { data: rows.map((r) => (call.select === '*' ? r : Object.fromEntries(call.select.split(',').map((c) => [c.trim(), r[c.trim()]])))), error: null }
    }
    const q = {
      select(cols = '*') {
        call.select = cols
        return q
      },
      eq(c: string, v: unknown) {
        call.filters.push(['eq', c, v])
        return q
      },
      in(c: string, v: unknown[]) {
        call.filters.push(['in', c, v])
        return q
      },
      gte(c: string, v: unknown) {
        call.filters.push(['gte', c, v])
        return q
      },
      lte(c: string, v: unknown) {
        call.filters.push(['lte', c, v])
        return q
      },
      or(f: string) {
        call.filters.push(['or', f])
        return q
      },
      textSearch() {
        throw new Error('not used')
      },
      order(c: string, o?: { ascending?: boolean }) {
        orders = [...orders, [c, o?.ascending !== false]]
        return q
      },
      range(a: number, b: number) {
        call.range = [a, b]
        return q
      },
      maybeSingle() {
        single = true
        return q
      },
      then(res: (v: unknown) => unknown, rej?: (e: unknown) => unknown) {
        return Promise.resolve(run()).then(res, rej)
      },
    }
    return q
  }
  return { client: { from: (t: string) => builder(t) } as unknown as SupabaseClient, calls }
}

const ONC = rawSpecialtyValues(['oncology'])[0]
const ev = (id: number, p: Row = {}): Row => ({
  id,
  conference_name: `Event ${id}`,
  specialty: ONC,
  society: null,
  is_non_clinical: false,
  start_date: '2027-01-01',
  end_date: null,
  event_type: 'conference',
  event_format: 'in_person',
  region: null,
  location_regions: null,
  place_scope: 'uk',
  country: 'United Kingdom',
  cpd_accredited: false,
  abstract_open: false,
  ...p,
})

const BASIS: ForYouBasis = {
  ...EMPTY_BASIS,
  specialties: ['oncology'],
  hasPrimarySpecialty: true,
  societies: ['BAUS'],
  home: { kind: 'uk', region: 'London' },
}

describe('queryForYou', () => {
  it('merges the branches by id (an event in two branches counts once), orders home region first, pages exactly', async () => {
    const rows = [
      ev(1, { start_date: '2027-01-10', region: 'Scotland' }),
      ev(2, { start_date: '2027-05-01', region: 'London', society: 'BAUS' }), // both branches
      ev(3, { specialty: 'Urology', society: 'BAUS', start_date: '2027-02-01', region: 'Wales' }),
      ev(4, { specialty: 'Urology', start_date: '2027-01-02' }), // matches nothing
      ev(5, { start_date: '2026-12-01' }), // past
      ev(6, { start_date: '2027-01-03', place_scope: 'online', country: null }),
    ]
    const { client, calls } = fakeClient({ directory_events: rows })
    const p1 = await queryForYou(client, { pageSize: 2, page: 1 }, BASIS, TODAY)
    expect(p1.total).toBe(4)
    expect(p1.rows.map((r) => r.id)).toEqual([2, 1])
    const p2 = await queryForYou(client, { pageSize: 2, page: 2 }, BASIS, TODAY)
    expect(p2.rows.map((r) => r.id)).toEqual([3, 6])
    const p3 = await queryForYou(client, { pageSize: 2, page: 3 }, BASIS, TODAY)
    expect(p3.rows).toEqual([])
    expect(p3.total).toBe(4)
    expect(p1.truncated).toBe(false)
    // light candidate reads, then ONE full read of the page's ids only
    const full = calls.filter((c) => c.select === '*')
    expect(full.length).toBe(2)
    expect(full[0].filters).toEqual([['in', 'id', [2, 1]]])
    expect(calls.filter((c) => c.select !== '*').every((c) => c.select.startsWith('id, start_date'))).toBe(true)
  })

  it('keeps the directory filters on every branch', async () => {
    const rows = [ev(1, { event_type: 'course' }), ev(2, { society: 'BAUS', specialty: 'Urology' }), ev(3)]
    const { client } = fakeClient({ directory_events: rows })
    const page = await queryForYou(client, { type: ['course'] }, BASIS, TODAY)
    expect(page.rows.map((r) => r.id)).toEqual([1])
  })

  it('pages each branch past the 1000-row cap and stops at the candidate cap (flagged truncated)', async () => {
    const many = Array.from({ length: CANDIDATE_CAP + 5 }, (_, i) => ev(i + 1, { start_date: `2027-01-${String((i % 28) + 1).padStart(2, '0')}` }))
    const { client, calls } = fakeClient({ directory_events: many })
    const page = await queryForYou(client, { pageSize: 10 }, { ...BASIS, societies: [] }, TODAY)
    expect(page.truncated).toBe(true)
    expect(page.total).toBe(CANDIDATE_CAP)
    const reads = calls.filter((c) => c.select !== '*')
    expect(reads.length).toBe(CANDIDATE_CAP / CANDIDATE_PAGE)
    expect(reads.map((c) => c.range)).toEqual([
      [0, 999],
      [1000, 1999],
      [2000, 2999],
    ])
  })

  it('keeps undated and ongoing events (the All tab upcoming + ongoing groups), drops past ones', async () => {
    const rows = [
      ev(1, { start_date: '2027-01-10' }),
      ev(2, { start_date: null }),
      ev(3, { start_date: '2026-12-10', end_date: '2026-12-15' }),
      ev(4, { start_date: '2026-12-10', end_date: '2026-12-12' }),
    ]
    const { client } = fakeClient({ directory_events: rows })
    const p = await queryForYou(client, {}, BASIS, TODAY)
    expect(p.rows.map((r) => r.id).sort()).toEqual([1, 2, 3])
  })

  it('answers an empty page without querying when there is nothing to base the tab on', async () => {
    const { client, calls } = fakeClient({ directory_events: [ev(1)] })
    const page = await queryForYou(client, {}, EMPTY_BASIS, TODAY)
    expect(page).toEqual({ rows: [], total: 0, page: 1, pageSize: 30, truncated: false })
    expect(calls).toEqual([])
  })

  it('a branch read error is thrown (the tab shows its error state), never an empty "for you" list', async () => {
    const { client } = fakeClient({ directory_events: new Error('boom') })
    await expect(queryForYou(client, {}, BASIS, TODAY)).rejects.toBeTruthy()
  })
})

describe('loadForYouBasis', () => {
  it('reads the profile (slug or legacy label), additional specialties, home place, follows and usable saved searches', async () => {
    const { client } = fakeClient({
      user_profiles: [{ id: 'u1', specialty: 'Clinical Oncology', extra_specialties: ['cardiology', 'oncology', 'nonsense'], home_region: 'London', home_country: null }],
      user_follows: [{ user_id: 'u1', society_code: 'RCP' }, { user_id: 'u2', society_code: 'ESMO' }],
      saved_searches: [
        { id: 's1', user_id: 'u1', name: 'n', query: 'q=asco', created_at: '2026-12-01', last_alerted_at: null },
        { id: 's2', user_id: 'u1', name: 'n', query: 'nonclinical=1', created_at: '2026-12-02', last_alerted_at: null },
      ],
    })
    const b = await loadForYouBasis(client, 'u1')
    expect(b.specialties).toEqual(['oncology', 'cardiology'])
    expect(b.home).toEqual({ kind: 'uk', region: 'London' })
    expect(b.societies).toEqual(['RCP'])
    expect(b.searches.map((s) => s.id)).toEqual(['s1'])
  })

  it('tolerates a database without the new profile columns yet (no follows / saved searches rows)', async () => {
    const { client } = fakeClient({ user_profiles: [{ id: 'u1', specialty: 'oncology' }], user_follows: [], saved_searches: [] })
    const b = await loadForYouBasis(client, 'u1')
    expect(b).toEqual({ specialties: ['oncology'], hasPrimarySpecialty: true, societies: [], searches: [], home: { kind: 'none' } })
  })

  it('a follows or saved-search read ERROR throws (error state), never silently drops the branch; no rows is fine', async () => {
    const down = Object.assign(new Error('relation does not exist'), { code: '42P01' })
    const prof = [{ id: 'u1', specialty: null }]
    await expect(loadForYouBasis(fakeClient({ user_profiles: prof, user_follows: down, saved_searches: [] }).client, 'u1')).rejects.toBeInstanceOf(ForYouProfileError)
    await expect(loadForYouBasis(fakeClient({ user_profiles: prof, user_follows: [], saved_searches: down }).client, 'u1')).rejects.toBeInstanceOf(ForYouProfileError)
    const ok = await loadForYouBasis(fakeClient({ user_profiles: prof, user_follows: [], saved_searches: [] }).client, 'u1')
    expect(ok.societies).toEqual([])
  })

  it('throws when the profile cannot be read', async () => {
    const { client } = fakeClient({ user_profiles: new Error('down'), user_follows: [], saved_searches: [] })
    await expect(loadForYouBasis(client, 'u1')).rejects.toBeInstanceOf(ForYouProfileError)
  })
})

// E3.2: a saved-search alert matches with the SAME filters as the directory. The directory builds its queries
// through directoryFilterSpec (directory-filter-spec.ts); the alert job has a Python port
// (medconf-scraper/fire_specialty_alerts.py). Both sides run the vectors in fixtures/saved-search-vectors.json
// (medconf-scraper/test_e3_alerts.py is the Python half), so changing either side alone fails CI.
process.env.TZ = 'UTC'

import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { createClient } from '@supabase/supabase-js'
import { parseDirectoryUrl } from '@/lib/directory-url'
import { applyFilterSpec, directoryFilterSpec, type FilterOp } from '@/lib/directory-filter-spec'
import { rawValuesForParent, RAW_TO_CANONICAL } from '@/lib/taxonomy/specialties'
import { normaliseSavedSearchQuery, savedSearchProblem } from '@/lib/saved-searches'

type VectorOp = [string, string, unknown?]
const vectors = JSON.parse(readFileSync(resolve(__dirname, 'fixtures/saved-search-vectors.json'), 'utf8')) as {
  today: string
  supported: Array<{ name: string; query: string; spec: VectorOp[] }>
  unsupported: Array<{ name: string; query: string; problem: string }>
  wire: { query: string; params: string[][] }
}
const today = new Date(`${vectors.today}T12:00:00Z`)

/** Expand {"$parents": [...]} and sort specialty lists, so both languages compare the same thing. */
function canonical(ops: ReadonlyArray<VectorOp | FilterOp>): unknown[] {
  return ops.map((op) => {
    const [kind, col, val] = op as VectorOp
    if (kind === 'in' && col === 'specialty') {
      const list = val && typeof val === 'object' && '$parents' in (val as object)
        ? ((val as { $parents: string[] }).$parents).flatMap((s) => rawValuesForParent(s))
        : (val as string[])
      return [kind, col, [...list].sort()]
    }
    return val === undefined ? [kind, col] : [kind, col, val]
  })
}

describe('saved-search vectors: TypeScript side', () => {
  for (const v of vectors.supported) {
    it(`spec: ${v.name}`, () => {
      expect(savedSearchProblem(v.query)).toBeNull()
      const spec = directoryFilterSpec(parseDirectoryUrl(v.query), today)
      expect(canonical(spec)).toEqual(canonical(v.spec))
    })
  }
  for (const v of vectors.unsupported) {
    it(`refused: ${v.name}`, () => {
      expect(savedSearchProblem(v.query)).toBe(v.problem)
    })
  }

  it('every supported vector is already in normalised form (what the website stores)', () => {
    for (const v of vectors.supported) {
      // Re-normalising may reorder parameters but never changes the filter spec.
      const again = normaliseSavedSearchQuery(parseDirectoryUrl(v.query))
      expect(savedSearchProblem(again)).toBeNull()
      expect(canonical(directoryFilterSpec(parseDirectoryUrl(again), today))).toEqual(canonical(v.spec))
    }
  })

  it('the vectors cover every operation kind and every filter column the directory uses', () => {
    const cols = new Set<string>()
    const kinds = new Set<string>()
    for (const v of vectors.supported) for (const op of v.spec) { kinds.add(op[0]); cols.add(op[0] === 'or' ? String(op[1]).split('.')[0] : op[1]) }
    expect([...kinds].sort()).toEqual(['eq', 'fts', 'gte', 'in', 'lte', 'or'])
    for (const c of ['event_format', 'event_type', 'specialty', 'region', 'place_scope', 'country', 'is_non_clinical', 'society',
      'cpd_accredited', 'abstract_open', 'next_early_bird_deadline', 'start_date', 'end_date', 'price_band', 'search_vector']) {
      expect(cols.has(c), c).toBe(true)
    }
  })

  it('the taxonomy JSON the Python job reads has the same raw -> parent map as specialties.ts', () => {
    const json = JSON.parse(readFileSync(resolve(__dirname, '../taxonomy/specialties.json'), 'utf8')) as { rawToCanonical: Record<string, string> }
    expect(json.rawToCanonical).toEqual(RAW_TO_CANONICAL)
  })
})

describe('wire format: what postgrest-js actually sends (the Python test checks postgrest-py against the same list)', () => {
  it(vectors.wire.query, () => {
    expect(savedSearchProblem(vectors.wire.query)).toBeNull()
    // Builds the request only; nothing is sent (no await).
    const builder = createClient('http://localhost.invalid', 'test-anon-key').from('directory_events').select('id')
    const q = applyFilterSpec(builder, directoryFilterSpec(parseDirectoryUrl(vectors.wire.query), today)) as { url: URL }
    const params = [...q.url.searchParams.entries()].filter(([k]) => k !== 'select')
    expect(params).toEqual(vectors.wire.params)
  })
})

describe('applyFilterSpec sends each operation to supabase-js unchanged', () => {
  it('records the calls in order; fts becomes a websearch textSearch, or the ilike fallback', () => {
    const calls: unknown[][] = []
    const rec: Record<string, (...a: unknown[]) => unknown> = {}
    for (const m of ['in', 'eq', 'gte', 'lte', 'or', 'textSearch']) rec[m] = (...a: unknown[]) => { calls.push([m, ...a]); return rec }
    const ops: FilterOp[] = [['in', 'society', ['ESMO']], ['eq', 'is_non_clinical', false], ['or', 'x.eq.1'], ['fts', 'search_vector', 'lung']]
    applyFilterSpec(rec, ops)
    expect(calls).toEqual([
      ['in', 'society', ['ESMO']],
      ['eq', 'is_non_clinical', false],
      ['or', 'x.eq.1'],
      ['textSearch', 'search_vector', 'lung', { type: 'websearch', config: 'english' }],
    ])
    calls.length = 0
    applyFilterSpec(rec, [['fts', 'search_vector', 'lung']], true)
    expect(calls).toEqual([['or', 'conference_name.ilike.%lung%,specialty.ilike.%lung%,city.ilike.%lung%']])
  })
})

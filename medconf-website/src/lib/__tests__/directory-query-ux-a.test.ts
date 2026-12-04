import { describe, expect, it } from 'vitest'
import { parseDirectoryUrl, serializeDirectoryFilters } from '../directory-url'
import { DEFAULT_FILTERS, countActiveFilters, defaultSortFor, queryDirectory, queryFacets, sortAfterQueryChange } from '../directory-query'

/** A chainable, awaitable query builder that records every call into `calls`. */
function recordingBuilder(result: { data: unknown; count?: number }, calls: Array<[string, unknown[]]>): unknown {
  const proxy: unknown = new Proxy(
    {},
    {
      get(_t, prop: string) {
        if (prop === 'then') return (resolve: (v: unknown) => void) => resolve({ error: null, count: 0, ...result })
        return (...args: unknown[]) => {
          calls.push([prop, args])
          return proxy
        }
      },
    }
  )
  return proxy
}

function fakeSupabase(opts: { table?: { data: unknown; count?: number }; rpc?: Record<string, { data: unknown; error?: unknown }> }) {
  const tableCalls: Array<[string, unknown[]]> = []
  const rpcCalls: Array<{ fn: string; args: Record<string, unknown> }> = []
  const client = {
    from() {
      return recordingBuilder(opts.table ?? { data: [] }, tableCalls)
    },
    rpc(fn: string, args: Record<string, unknown>) {
      rpcCalls.push({ fn, args })
      const r = opts.rpc?.[fn] ?? { data: null }
      return Promise.resolve({ error: null, ...r })
    },
  }
  return { client: client as never, tableCalls, rpcCalls }
}

const row = (id: number) => ({
  id, conference_name: `Event ${id}`, specialty: null, event_type: 'conference', start_date: '2027-01-01', end_date: null,
  event_format: 'in_person', is_sold_out: false, cpd_accredited: false, cpd_points: null, abstract_open: false,
  abstract_deadline: null, abstract_deadline_note: null, organiser_url: null, booking_url: null, source_url: `u${id}`,
  is_on_demand: false, is_flagship: false, created_at: '', updated_at: '', source_id: 1, society: 'X', source_short_name: 'X',
  price_from: null, price_currency: null, place_scope: 'uk', price_from_gbp: null,
})

describe('URL: scope / countries / non-clinical / price band', () => {
  it('round-trips scope, country names and the non-clinical switch', () => {
    const f = { ...DEFAULT_FILTERS, scope: 'international' as const, countryName: ['Spain', 'Singapore'], nonClinical: true, price: '300-500' as const }
    const qs = serializeDirectoryFilters(f).toString()
    expect(qs).toContain('scope=international')
    expect(qs).toContain('nonclinical=1')
    expect(parseDirectoryUrl(qs)).toEqual(f)
  })
  it('keeps old shared links working: country=uk|international becomes scope', () => {
    expect(parseDirectoryUrl('country=uk').scope).toBe('uk')
    expect(parseDirectoryUrl('country=international').scope).toBe('international')
    expect(parseDirectoryUrl('scope=online').scope).toBe('online')
    expect(parseDirectoryUrl('scope=online&country=uk').scope).toBe('online')
    expect(parseDirectoryUrl('country=mars').scope).toBeNull()
  })
  it('maps the legacy under-300 price to the 100-300 band and accepts every new band', () => {
    expect(parseDirectoryUrl('price=under-300').price).toBe('100-300')
    expect(parseDirectoryUrl('maxPrice=250').price).toBe('100-300')
    for (const b of ['free', 'under-100', '100-300', '300-500', 'over-500']) expect(parseDirectoryUrl(`price=${b}`).price).toBe(b)
    expect(parseDirectoryUrl('price=over-300').price).toBe('any')
  })
  it('non-clinical is off unless nonclinical=1', () => {
    expect(parseDirectoryUrl('').nonClinical).toBe(false)
    expect(parseDirectoryUrl('nonclinical=0').nonClinical).toBe(false)
    expect(parseDirectoryUrl('nonclinical=1').nonClinical).toBe(true)
  })
})

describe('sort defaults follow the search term', () => {
  it('Relevance is the default only when q is set', () => {
    expect(defaultSortFor('')).toBe('date')
    expect(defaultSortFor('  ')).toBe('date')
    expect(defaultSortFor('esmo')).toBe('relevance')
    expect(parseDirectoryUrl('q=esmo').sort).toBe('relevance')
    expect(parseDirectoryUrl('').sort).toBe('date')
  })
  it('relevance without a term falls back to date; an explicit sort wins', () => {
    expect(parseDirectoryUrl('sort=relevance').sort).toBe('date')
    expect(parseDirectoryUrl('q=esmo&sort=price').sort).toBe('price')
    expect(parseDirectoryUrl('q=esmo&sort=date').sort).toBe('date')
    expect(parseDirectoryUrl('sort=deadline').sort).toBe('deadline')
  })
  it('the URL omits the sort only when it is the default for the term', () => {
    expect(serializeDirectoryFilters({ ...DEFAULT_FILTERS, q: 'esmo', sort: 'relevance' }).toString()).toBe('q=esmo')
    expect(serializeDirectoryFilters({ ...DEFAULT_FILTERS, q: 'esmo', sort: 'date' }).toString()).toBe('q=esmo&sort=date')
    expect(serializeDirectoryFilters({ ...DEFAULT_FILTERS, sort: 'date' }).toString()).toBe('')
    expect(parseDirectoryUrl(serializeDirectoryFilters({ ...DEFAULT_FILTERS, q: 'esmo', sort: 'date' }))).toMatchObject({ q: 'esmo', sort: 'date' })
  })
  it('typing a term switches to relevance, clearing it goes back, explicit choices stay', () => {
    expect(sortAfterQueryChange({ q: '', sort: 'date' }, 'esmo')).toBe('relevance')
    expect(sortAfterQueryChange({ q: 'esmo', sort: 'relevance' }, '')).toBe('date')
    expect(sortAfterQueryChange({ q: 'esmo', sort: 'relevance' }, 'asco')).toBe('relevance')
    expect(sortAfterQueryChange({ q: '', sort: 'price' }, 'esmo')).toBe('price')
    expect(sortAfterQueryChange({ q: 'esmo', sort: 'date' }, 'asco')).toBe('date')
    expect(sortAfterQueryChange({ q: 'esmo', sort: 'deadline' }, '')).toBe('deadline')
  })
})

describe('countActiveFilters', () => {
  it('counts location as one filter and the non-clinical switch as one', () => {
    expect(countActiveFilters(DEFAULT_FILTERS)).toBe(0)
    expect(countActiveFilters({ ...DEFAULT_FILTERS, scope: 'uk', region: ['London', 'Wales'] })).toBe(1)
    expect(countActiveFilters({ ...DEFAULT_FILTERS, nonClinical: true, price: 'free', q: 'x' })).toBe(2)
  })
})

describe('queryDirectory filters', () => {
  it('hides non-clinical by default and applies scope, countries and the band', async () => {
    const { client, tableCalls } = fakeSupabase({ table: { data: [], count: 0 } })
    await queryDirectory(client, { sort: 'newest', scope: 'international', countryName: ['Spain'], price: '100-300' })
    expect(tableCalls).toContainEqual(['eq', ['is_non_clinical', false]])
    expect(tableCalls).toContainEqual(['eq', ['place_scope', 'international']])
    expect(tableCalls).toContainEqual(['in', ['country', ['Spain']]])
    expect(tableCalls).toContainEqual(['eq', ['price_band', '100-300']])
    expect(tableCalls.some(([m, a]) => m === 'eq' && a[0] === 'country_guess')).toBe(false)
  })
  it('drops the non-clinical filter when the switch is on', async () => {
    const { client, tableCalls } = fakeSupabase({ table: { data: [], count: 0 } })
    await queryDirectory(client, { sort: 'newest', nonClinical: true })
    expect(tableCalls.some(([m, a]) => m === 'eq' && a[0] === 'is_non_clinical')).toBe(false)
  })
  it('deadline sort: open deadlines first (nulls last), then start date', async () => {
    const { client, tableCalls } = fakeSupabase({ table: { data: [], count: 0 } })
    await queryDirectory(client, { sort: 'deadline' })
    const orders = tableCalls.filter(([m]) => m === 'order').map(([, a]) => a)
    expect(orders[0]).toEqual(['deadline_sort_key', { ascending: true, nullsFirst: false }])
    expect(orders[1]).toEqual(['start_date', { ascending: true, nullsFirst: false }])
  })
  it('price sort orders by the GBP equivalent, unknown last', async () => {
    const { client, tableCalls } = fakeSupabase({ table: { data: [], count: 0 } })
    await queryDirectory(client, { sort: 'price' })
    expect(tableCalls).toContainEqual(['order', ['price_from_gbp', { ascending: true, nullsFirst: false }]])
  })
})

describe('relevance path', () => {
  it('sends p_early_bird_soon: true when the early-bird filter is on', async () => {
    const { client, rpcCalls } = fakeSupabase({ rpc: { directory_relevance_ids: { data: [] } } })
    await queryDirectory(client, { q: 'ESMO', sort: 'relevance', earlyBirdSoon: true })
    expect(rpcCalls[0].fn).toBe('directory_relevance_ids')
    expect(rpcCalls[0].args.p_early_bird_soon).toBe(true)
  })
  it('asks the RPC for the page, then returns the rows in the RPC order with the RPC total', async () => {
    const { client, rpcCalls, tableCalls } = fakeSupabase({
      table: { data: [row(1), row(2), row(3)] }, // the view returns them in id order
      rpc: { directory_relevance_ids: { data: [{ id: 3, total: '41' }, { id: 1, total: '41' }, { id: 2, total: '41' }] } },
    })
    const page = await queryDirectory(client, { q: 'ESMO', sort: 'relevance', page: 2, pageSize: 3, scope: 'uk', price: 'free' })
    expect(rpcCalls[0].fn).toBe('directory_relevance_ids')
    expect(rpcCalls[0].args).toMatchObject({ p_q: 'ESMO', p_limit: 3, p_offset: 3, p_scope: 'uk', p_band: 'free', p_non_clinical: false, p_early_bird_soon: false })
    expect(tableCalls).toContainEqual(['in', ['id', [3, 1, 2]]])
    expect(page.rows.map((r) => r.id)).toEqual([3, 1, 2])
    expect(page.total).toBe(41)
  })
  it('an empty result returns no rows without a second query', async () => {
    const { client, tableCalls } = fakeSupabase({ rpc: { directory_relevance_ids: { data: [] } } })
    const page = await queryDirectory(client, { q: 'zzzz', sort: 'relevance' })
    expect(page).toMatchObject({ rows: [], total: 0 })
    expect(tableCalls).toEqual([])
  })
  it('relevance with no search term behaves as the date sort (no RPC call)', async () => {
    const { client, rpcCalls } = fakeSupabase({ table: { data: [], count: 0 } })
    await queryDirectory(client, { q: '', sort: 'relevance' })
    expect(rpcCalls).toEqual([])
  })
})

describe('queryFacets', () => {
  it('passes the new parameters and maps the new facet keys', async () => {
    const { client, rpcCalls } = fakeSupabase({
      rpc: {
        directory_facets: {
          data: { format: {}, type: {}, region: { London: 3 }, society: {}, cpd: {}, specialtyRaw: {}, non_clinical: 17, scope: { uk: 5, online: 2 }, country_name: { Spain: 4 }, band: { free: 1 }, societies_live: 148 },
        },
      },
    })
    const facets = await queryFacets(client, { scope: 'uk', countryName: ['Spain'], nonClinical: true, price: 'under-100' })
    expect(rpcCalls[0].args).toMatchObject({ p_scope: 'uk', p_country_name: ['Spain'], p_non_clinical: true, p_band: 'under-100', p_country: null, p_price: null })
    expect(facets).toMatchObject({ nonClinical: 17, scope: { uk: 5, online: 2 }, countryName: { Spain: 4 }, band: { free: 1 }, societiesLive: 148 })
  })
  it('societiesLive is null when the RPC predates it', async () => {
    const { client } = fakeSupabase({ rpc: { directory_facets: { data: {} } } })
    expect((await queryFacets(client)).societiesLive).toBeNull()
  })
})

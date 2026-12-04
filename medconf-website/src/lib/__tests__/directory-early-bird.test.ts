import { describe, expect, it, vi } from 'vitest'
import { parseDirectoryUrl, serializeDirectoryFilters } from '../directory-url'
import { DEFAULT_FILTERS, countActiveFilters, queryDirectory, queryFacets } from '../directory-query'

function recordingBuilder(calls: Array<[string, unknown[]]>): unknown {
  const proxy: unknown = new Proxy({}, {
    get(_t, prop: string) {
      if (prop === 'then') return (resolve: (v: unknown) => void) => resolve({ error: null, count: 0, data: [] })
      return (...args: unknown[]) => { calls.push([prop, args]); return proxy }
    },
  })
  return proxy
}
function fake() {
  const tableCalls: Array<[string, unknown[]]> = []
  const rpcCalls: Array<{ fn: string; args: Record<string, unknown> }> = []
  const client = {
    from: () => recordingBuilder(tableCalls),
    rpc: (fn: string, args: Record<string, unknown>) => { rpcCalls.push({ fn, args }); return Promise.resolve({ error: null, data: { early_bird_soon: 7 } }) },
  }
  return { client: client as never, tableCalls, rpcCalls }
}

describe('earlybird URL param', () => {
  it('parses ?earlybird=1 and defaults to false', () => {
    expect(parseDirectoryUrl('earlybird=1').earlyBirdSoon).toBe(true)
    expect(parseDirectoryUrl('').earlyBirdSoon).toBe(false)
    expect(parseDirectoryUrl('earlybird=0').earlyBirdSoon).toBe(false)
  })
  it('serialises only when on, and round-trips', () => {
    expect(serializeDirectoryFilters(DEFAULT_FILTERS).has('earlybird')).toBe(false)
    const f = { ...DEFAULT_FILTERS, earlyBirdSoon: true }
    expect(serializeDirectoryFilters(f).get('earlybird')).toBe('1')
    expect(parseDirectoryUrl(serializeDirectoryFilters(f))).toEqual(f)
  })
  it('counts as one active filter', () => {
    expect(countActiveFilters({ ...DEFAULT_FILTERS, earlyBirdSoon: true })).toBe(1)
  })
})

describe('earlyBirdSoon query and facets', () => {
  it('filters next_early_bird_deadline between today and today + 14 days', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-04T10:00:00Z'))
    try {
      const { client, tableCalls } = fake()
      await queryDirectory(client, { earlyBirdSoon: true })
      expect(tableCalls).toContainEqual(['gte', ['next_early_bird_deadline', '2026-12-04']])
      expect(tableCalls).toContainEqual(['lte', ['next_early_bird_deadline', '2026-12-18']])
    } finally {
      vi.useRealTimers()
    }
  })
  it('adds no early-bird filter by default', async () => {
    const { client, tableCalls } = fake()
    await queryDirectory(client, {})
    expect(JSON.stringify(tableCalls)).not.toContain('next_early_bird_deadline')
  })
  it('passes p_early_bird_soon to directory_facets and reads the count', async () => {
    const { client, rpcCalls } = fake()
    const facets = await queryFacets(client, { earlyBirdSoon: true })
    expect(rpcCalls[0].fn).toBe('directory_facets')
    expect(rpcCalls[0].args.p_early_bird_soon).toBe(true)
    expect(facets.earlyBirdSoon).toBe(7)
  })
})

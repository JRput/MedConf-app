// Kinetic D2: the expanded directory row lives in `?open=<id>`. It must never leak into the filters or break the
// parse/serialise round trip, and any filter change (which rebuilds the query from DirectoryFilters) must drop it.
import { describe, expect, it } from 'vitest'
import { OPEN_PARAM, parseDirectoryUrl, parseOpenParam, serializeDirectoryFilters, withOpenParam } from '@/lib/directory-url'

describe('?open= param', () => {
  it('parses positive whole ids only', () => {
    expect(parseOpenParam('open=42')).toBe(42)
    expect(parseOpenParam(new URLSearchParams('q=x&open=7'))).toBe(7)
    for (const bad of ['', 'open=', 'open=0', 'open=-3', 'open=1.5', 'open=abc', 'open=12abc', 'open=%20', 'open=99999999999999999999']) {
      expect(parseOpenParam(bad)).toBeNull()
    }
  })

  it('does not change the filters: parse with and without open is identical', () => {
    const base = 'q=cardio&specialty=Cardiology&scope=uk&price=100-300&sort=deadline&page=3'
    expect(parseDirectoryUrl(`${base}&open=12`)).toEqual(parseDirectoryUrl(base))
    expect(parseDirectoryUrl('open=5')).toEqual(parseDirectoryUrl(''))
  })

  it('serialise(parse(url)) drops open, so any filter / sort / page change clears it', () => {
    const f = parseDirectoryUrl('specialty=Oncology&open=12')
    const qs = serializeDirectoryFilters({ ...f, page: 2 }).toString()
    expect(qs).not.toContain(OPEN_PARAM)
    expect(parseDirectoryUrl(qs)).toEqual({ ...f, page: 2 })
  })

  it('withOpenParam sets, replaces and removes open and keeps every other param byte for byte', () => {
    const src = 'specialty=Oncology%2CCardiology&view=foryou&page=2'
    const opened = withOpenParam(src, 12)
    expect(opened.get('open')).toBe('12')
    expect(opened.get('specialty')).toBe('Oncology,Cardiology')
    expect(opened.get('view')).toBe('foryou')
    expect(withOpenParam(opened, 30).getAll('open')).toEqual(['30'])
    const closed = withOpenParam(opened, null)
    expect(closed.has('open')).toBe(false)
    expect(closed.toString()).toBe(new URLSearchParams(src).toString())
    // never writes a nonsense id
    expect(withOpenParam(src, 0).has('open')).toBe(false)
    expect(withOpenParam(src, Number.NaN).has('open')).toBe(false)
  })

  it('round trip: an opened URL parses back to the same id and the same filters', () => {
    const src = 'q=heart&format=online&open=9'
    const next = withOpenParam(withOpenParam(src, null), 9)
    expect(parseOpenParam(next)).toBe(9)
    expect(parseDirectoryUrl(next)).toEqual(parseDirectoryUrl(src))
  })
})

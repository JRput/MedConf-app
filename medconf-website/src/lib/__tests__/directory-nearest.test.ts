// ATLAS-P2-T2: the directory's "Nearest" sort is sorted on the device only.
//   - sort=nearest survives in the URL (the list needs it) but every server reader treats it exactly like sort=date
//   - no distance, place or coordinate exists in the directory's filters, so none can reach a URL or a request
//   - the Map button carries the filters to the Atlas and drops sort / page / page size / region
//   - the place is kept in module memory only (no storage, no cookie)
//   - static guards over the code that handles the place
import { afterEach, describe, expect, it, vi } from 'vitest'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { parseDirectoryUrl, serializeDirectoryFilters } from '@/lib/directory-url'
import { DEFAULT_FILTERS, queryDirectory, serverDirectoryFilters, serverSortFor, sortAfterQueryChange, type DirectoryFilters } from '@/lib/directory-query'
import { withView } from '@/lib/for-you'
import { atlasHrefFor } from '@/components/directory/atlas-link'
import { forgetPlace, rememberPlace, rememberUnits, rememberedPlace, rememberedUnits } from '@/components/directory/nearest-memory'

const f = (over: Partial<DirectoryFilters> = {}): DirectoryFilters => ({ ...DEFAULT_FILTERS, ...over })

/** A chainable, awaitable query builder that records every call (as in directory-query-ux-a.test.ts). */
function recordingBuilder(calls: Array<[string, unknown[]]>): unknown {
  const proxy: unknown = new Proxy(
    {},
    {
      get(_t, prop: string) {
        if (prop === 'then') return (resolve: (v: unknown) => void) => resolve({ error: null, count: 0, data: [] })
        return (...args: unknown[]) => {
          calls.push([prop, args])
          return proxy
        }
      },
    }
  )
  return proxy
}
function fakeSupabase() {
  const tableCalls: Array<[string, unknown[]]> = []
  const rpcCalls: string[] = []
  const client = {
    from: () => recordingBuilder(tableCalls),
    rpc: (fn: string) => {
      rpcCalls.push(fn)
      return Promise.resolve({ error: null, data: [] })
    },
  }
  return { client: client as never, tableCalls, rpcCalls }
}

describe('sort=nearest in the URL', () => {
  it('is read and written by the directory URL (the device list needs it)', () => {
    expect(parseDirectoryUrl('sort=nearest').sort).toBe('nearest')
    expect(serializeDirectoryFilters(f({ sort: 'nearest' })).toString()).toBe('sort=nearest')
    expect(parseDirectoryUrl('sort=nearest&q=cardio').sort).toBe('nearest')
  })

  it('a search term keeps an explicit Nearest, like any explicit sort', () => {
    expect(sortAfterQueryChange({ q: '', sort: 'nearest' }, 'heart')).toBe('nearest')
    expect(sortAfterQueryChange({ q: 'heart', sort: 'nearest' }, '')).toBe('nearest')
  })
})

describe('the server never sorts by distance', () => {
  it('serverDirectoryFilters / serverSortFor turn nearest into date and leave every other sort alone', () => {
    expect(serverSortFor('nearest')).toBe('date')
    for (const s of ['date', 'newest', 'price', 'relevance', 'deadline'] as const) expect(serverSortFor(s)).toBe(s)
    const before = f({ sort: 'nearest', specialty: ['cardiology'], page: 3 })
    const after = serverDirectoryFilters(before)
    expect(after).toEqual({ ...before, sort: 'date' })
    expect(before.sort).toBe('nearest') // not mutated
  })

  it('queryDirectory runs the date query, call for call, for sort=nearest (no other order, no RPC)', async () => {
    const date = fakeSupabase()
    const nearest = fakeSupabase()
    await queryDirectory(date.client, f({ sort: 'date' }))
    await queryDirectory(nearest.client, f({ sort: 'nearest' }))
    expect(nearest.tableCalls).toEqual(date.tableCalls)
    expect(nearest.rpcCalls).toEqual([])
    const orders = nearest.tableCalls.filter(([m]) => m === 'order').map(([, a]) => a[0])
    expect(orders.length).toBeGreaterThan(0)
    for (const o of orders) expect(['start_date', 'end_date']).toContain(o)
  })

  it('the request the client sends is built from the server filters: no sort=nearest, nothing about a place', () => {
    const shown = f({ sort: 'nearest', specialty: ['cardiology'], format: ['in_person'] })
    const qs = withView(serializeDirectoryFilters(serverDirectoryFilters(shown)), 'all').toString()
    expect(qs).toBe('format=in_person&specialty=cardiology')
  })
})

describe('no coordinate can ever reach a directory URL', () => {
  it('the directory filters have no field for a place or a distance', () => {
    const keys = Object.keys(DEFAULT_FILTERS)
    for (const k of keys) expect(k).not.toMatch(/lat|lon|lng|near|place|coord|dist|geo|loc/i)
  })

  it('a place smuggled into the address is dropped on the next write', () => {
    const parsed = parseDirectoryUrl('sort=nearest&lat=53.7997&lon=-1.5492&near=53.8,-1.55&at=-1.5,53.8,7')
    const written = serializeDirectoryFilters(parsed).toString()
    expect(written).toBe('sort=nearest')
    expect(atlasHrefFor(parsed)).toBe('/atlas')
  })
})

describe('the Map button', () => {
  it('opens the Atlas with the same filters, dropping sort, page and page size; a region rides along (F-A8 M2)', () => {
    const href = atlasHrefFor(
      f({ sort: 'nearest', page: 4, pageSize: 60, region: ['London'], specialty: ['cardiology'], countryName: ['France'], abstractsOpen: true, q: 'heart', nonClinical: true })
    )
    const url = new URL(href, 'https://x.test')
    expect(url.pathname).toBe('/atlas')
    const p = url.searchParams
    expect(p.get('specialty')).toBe('cardiology')
    expect(p.get('countries')).toBe('France')
    expect(p.get('abstractsOpen')).toBe('1')
    expect(p.get('q')).toBe('heart')
    expect(p.get('nonclinical')).toBe('1')
    // the map does not use the region, but carries it back to the directory untouched
    expect(p.get('region')).toBe('London')
    for (const k of ['sort', 'page', 'pageSize', 'month', 'city', 'event', 'at']) expect(p.has(k)).toBe(false)
  })

  it('no filters → plain /atlas', () => {
    expect(atlasHrefFor(f())).toBe('/atlas')
    expect(atlasHrefFor(f({ sort: 'price' }))).toBe('/atlas')
  })
})

describe('the place is kept in module memory only', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    forgetPlace()
    rememberUnits('mi')
  })

  it('remembers a copy, forgets it, and touches no storage or cookie', () => {
    const touched: string[] = []
    const trap = (name: string) =>
      new Proxy({}, { get: (_t, k) => { touched.push(`${name}.${String(k)}`); return () => undefined }, set: (_t, k) => { touched.push(`${name}.${String(k)}=`); return true } })
    vi.stubGlobal('localStorage', trap('localStorage'))
    vi.stubGlobal('sessionStorage', trap('sessionStorage'))
    vi.stubGlobal('document', trap('document'))

    const p = { lat: 53.8, lon: -1.55, label: 'Leeds' }
    rememberPlace(p)
    p.lat = 0
    expect(rememberedPlace()).toEqual({ lat: 53.8, lon: -1.55, label: 'Leeds' })
    rememberUnits('km')
    expect(rememberedUnits()).toBe('km')
    forgetPlace()
    expect(rememberedPlace()).toBeNull()
    expect(touched).toEqual([])
  })
})

/* ------------------------------------------------------------------ static guards */

const SRC = join(__dirname, '..', '..')
function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name)
    if (statSync(full).isDirectory()) return name === '__tests__' ? [] : files(full)
    return /\.(tsx?)$/.test(name) ? [full] : []
  })
}
const DIRECTORY = [...files(join(SRC, 'components', 'directory')), join(SRC, 'lib', 'atlas', 'nearest.ts')].map((p) => ({
  path: relative(SRC, p).split('\\').join('/'),
  text: readFileSync(p, 'utf8'),
}))
const text = (path: string) => DIRECTORY.find((f) => f.path === path)!.text
const NEAREST_FILES = ['components/directory/NearestResults.tsx', 'components/directory/NearestPlaceCard.tsx', 'components/directory/nearest-memory.ts', 'lib/atlas/nearest.ts']

describe('static guards: the Nearest code never stores or sends the place', () => {
  it('no file that handles the place (or the list page around it) touches browser storage or cookies', () => {
    // (CommandPalette's recent searches and FilterSection's open/closed sections have their own, listed storage keys;
    // neither ever sees the place.)
    const nearest = [...NEAREST_FILES, 'components/directory/DirectoryClient.tsx', 'components/directory/ResultsList.tsx', 'components/directory/SortMenu.tsx', 'components/directory/atlas-link.ts']
    const hits = DIRECTORY.filter((f) => nearest.includes(f.path) && /localStorage|sessionStorage|indexedDB|document\.cookie|cookies\(\)\.set/.test(f.text)).map((f) => f.path)
    expect(hits).toEqual([])
    expect(DIRECTORY.filter((f) => nearest.includes(f.path))).toHaveLength(nearest.length)
  })

  it('geolocation is read in one place only, inside the "Use my location" handler: blocked check first, coarse, with a timeout', () => {
    const users = DIRECTORY.filter((f) => /navigator\.geolocation/.test(f.text)).map((f) => f.path)
    expect(users).toEqual(['components/directory/NearestPlaceCard.tsx'])
    const card = text('components/directory/NearestPlaceCard.tsx')
    const handler = card.slice(card.indexOf('const useLocation = () => {'), card.indexOf('return (\n'))
    expect(handler).toContain('navigator.geolocation.getCurrentPosition')
    expect(handler).toContain('enableHighAccuracy: false')
    expect(handler).toMatch(/timeout: \d/)
    expect(handler).toContain('coarse(')
    expect(handler).toContain('if (policyAllowsLocation() === false) return townMode(BLOCKED_MESSAGE)')
    expect(handler.indexOf('policyAllowsLocation()')).toBeLessThan(handler.indexOf('getCurrentPosition'))
    expect(card.split('geolocation').length).toBe(handler.split('geolocation').length)
    expect(card).toContain(`export const BLOCKED_MESSAGE = "Location isn't available on this page right now. Choose a town instead."`)
  })

  it('the only requests are /api/directory (from the server filters) and a parameterless /api/atlas', () => {
    const fetches = DIRECTORY.flatMap((f) => [...f.text.matchAll(/fetch\(\s*(['"`])([^'"`]+)\1/g)].map((m) => `${f.path}:${m[2]}`))
    expect(fetches.sort()).toEqual(
      [
        'components/directory/CommandPalette.tsx:/api/directory?${params.toString()}',
        'components/directory/DirectoryClient.tsx:/api/directory?${params.toString()}',
        'components/directory/NearestResults.tsx:/api/atlas',
      ].sort()
    )
    const client = text('components/directory/DirectoryClient.tsx')
    expect(client).toContain('const params = withView(serializeDirectoryFilters(serverFilters), view)')
  })

  it('the code holding the place never writes an address, history entry or analytics event', () => {
    for (const path of NEAREST_FILES) {
      const t = text(path)
      expect([path, /router|history\.|replaceState|pushState|location\.(assign|replace|href)|URLSearchParams|gtag|sendBeacon|track\(/.test(t)]).toEqual([path, false])
    }
    // DirectoryClient's own address writers only ever serialise the filters (or the open row on the date list).
    const client = text('components/directory/DirectoryClient.tsx')
    const pushes = [...client.matchAll(/router\.push\(([^)]*)\)/g)].map((m) => m[1])
    expect(pushes).toEqual(['qs ? `${pathname}?${qs}` : pathname, { scroll: false }'])
    expect(client).toContain('const params = withView(serializeDirectoryFilters(next), nextView)')
    expect([...client.matchAll(/replaceState\(/g)]).toHaveLength(1)
    expect(client).toContain('const qs = withOpenParam(window.location.search, id).toString()')
  })

  it('the Nearest list keeps its open row in state, not in ?open=', () => {
    const list = text('components/directory/NearestResults.tsx')
    expect(list).toContain('const [openId, setOpenId] = React.useState<number | null>(null)')
    expect(list).toContain('onOpenChange={setOpenId}')
    expect(list).not.toMatch(/withOpenParam|OPEN_PARAM/)
  })

  it('the map engine is never loaded by the directory', () => {
    expect(DIRECTORY.filter((f) => /maplibre|AtlasMap|AtlasApp/.test(f.text)).map((f) => f.path)).toEqual([])
  })
})

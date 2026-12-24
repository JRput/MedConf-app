// The public Atlas teaser's data (ATLAS-P2-T1): atlas_preview() → the engine's pins, the totals, and the sign-in links.
import { describe, expect, it } from 'vitest'
import { cityFeatures, countryFeatures } from '@/lib/atlas/group'
import { iconImageExpr } from '@/lib/atlas/pins'
import { safeNextPath } from '@/lib/auth/password'
import { isSafeNext } from '@/lib/auth/urls'
import { parseAtlasUrl } from '@/lib/atlas/url'
import {
  parseAtlasPreview,
  placeLabel,
  teaserData,
  teaserNext,
  teaserPlacements,
  teaserSignInHref,
  teaserSignUpHref,
  teaserTotals,
  type AtlasPreview,
} from '@/lib/atlas/teaser'

// Shaped like the live function's answer (2026-12-23: 333 places, placed 1,192, online 595, unplaced 92). A course
// running in London and Leeds is in both places' n, so the pin sum (12) is more than the distinct placed events (11).
const RAW = {
  generated: '2026-12-23',
  places: [
    { city: 'London', country: 'United Kingdom', lat: 51.51, lon: -0.13, n: 6 },
    { city: 'Leeds', country: 'United Kingdom', lat: 53.8, lon: -1.55, n: 2 },
    { city: 'Paris', country: 'France', lat: 48.86, lon: 2.35, n: 3 },
    { city: 'Hong Kong', country: null, lat: 22.28, lon: 114.16, n: 1 },
  ],
  placed: 11,
  online: 5,
  unplaced: 2,
}

const preview = parseAtlasPreview(RAW) as AtlasPreview

describe('parseAtlasPreview', () => {
  it('keeps exactly the known fields: places (city, country, lat, lon, n) and three totals', () => {
    expect(preview).not.toBeNull()
    expect(Object.keys(preview).sort()).toEqual(['online', 'placed', 'places', 'unplaced'])
    for (const p of preview.places) expect(Object.keys(p).sort()).toEqual(['city', 'country', 'lat', 'lon', 'n'])
    expect(preview.places).toHaveLength(4)
  })

  it('drops anything extra a later version of the function might add (never forwarded to the page)', () => {
    const withExtra = parseAtlasPreview({
      ...RAW,
      events: [{ id: 1, name: 'Secret Congress' }],
      places: [{ ...RAW.places[0], id: 99, name: 'Secret Congress', start: '2027-01-01', priceFrom: 450 }],
    })!
    expect(JSON.stringify(withExtra)).not.toMatch(/Secret|2027-01-01|450|"id"|"name"|"start"|events/)
  })

  it('drops rows without a city, a position or a positive count, and rounds positions to 2 dp', () => {
    const p = parseAtlasPreview({
      ...RAW,
      places: [
        { city: '  ', country: 'X', lat: 1, lon: 1, n: 1 },
        { city: 'Nowhere', country: 'X', lat: null, lon: 1, n: 1 },
        { city: 'Far', country: 'X', lat: 91, lon: 1, n: 1 },
        { city: 'Zero', country: 'X', lat: 1, lon: 1, n: 0 },
        { city: 'Half', country: 'X', lat: 1, lon: 1, n: 1.5 },
        { city: ' York ', country: ' ', lat: 53.95834, lon: -1.08271, n: 4 },
      ],
    })!
    expect(p.places).toEqual([{ city: 'York', country: null, lat: 53.96, lon: -1.08, n: 4 }])
  })

  it('refuses a payload that is not the expected shape', () => {
    expect(parseAtlasPreview(null)).toBeNull()
    expect(parseAtlasPreview('x')).toBeNull()
    expect(parseAtlasPreview({ places: 'no', placed: 1, online: 1, unplaced: 1 })).toBeNull()
    expect(parseAtlasPreview({ ...RAW, placed: -1 })).toBeNull()
    expect(parseAtlasPreview({ ...RAW, online: undefined })).toBeNull()
  })
})

describe('teaser pins', () => {
  const data = teaserData(preview)
  const p = teaserPlacements(preview, data)

  it('has places only: no events, no sessions (nothing for a card or tooltip to name)', () => {
    expect(data.events).toEqual([])
    expect(data.sessions).toEqual([])
    expect(data.places.map((x) => x.key)).toEqual(['p0', 'p1', 'p2', 'p3'])
    for (const g of p.cities.values()) expect(g.events).toEqual([])
  })

  it('a pin number is the place\'s count; the pins add up to the pin total (sum of n) and to at least the placed events', () => {
    const cities = cityFeatures(p).features.map((f) => f.properties.total)
    expect(cities).toEqual([6, 2, 3, 1])
    const sum = cities.reduce((a, b) => a + b, 0)
    expect(sum).toBe(p.pinTotal)
    expect(p.pinTotal).toBe(12)
    expect(p.pinTotal).toBeGreaterThanOrEqual(preview.placed)
    expect(p.placedEvents).toBe(11)
    expect(p.online).toBe(5)
    expect(p.unplaced).toBe(2)
  })

  it('country pins sum their cities (merged pins add up); a place without a country stands alone', () => {
    const byLabel = Object.fromEntries(countryFeatures(p).features.map((f) => [f.properties.label, f.properties]))
    expect(byLabel['United Kingdom']).toMatchObject({ total: 8, cities: 2 })
    expect(byLabel['France']).toMatchObject({ total: 3, cities: 1 })
    expect(byLabel['Hong Kong']).toMatchObject({ total: 1, cities: 1 })
    const countrySum = countryFeatures(p).features.reduce((a, f) => a + f.properties.total, 0)
    expect(countrySum).toBe(p.pinTotal)
  })

  it('one brand colour: every count sits in one status, so the engine picks the same pin colour everywhere', () => {
    for (const f of [...cityFeatures(p).features, ...countryFeatures(p).features]) {
      expect(f.properties).toMatchObject({ closing: 0, none: 0, closed: 0, open: f.properties.total })
    }
    // the engine's colour expression reads these counts; with only `open` set it always yields the same status
    expect(JSON.stringify(iconImageExpr('light'))).toContain('"open"')
  })
})

describe('teaser totals', () => {
  it('both numbers (F-A8 M1): distinct events and place listings = the sum of the pin numbers; online and unplaced; places without a country are not countries', () => {
    expect(teaserTotals(preview)).toEqual({ events: 11, listings: 12, places: 4, countries: 2, online: 5, unplaced: 2 })
    // the second number is exactly what the pins add up to
    expect(teaserTotals(preview).listings).toBe(teaserPlacements(preview).pinTotal)
    expect(teaserTotals(preview).listings).toBe(RAW.places.reduce((a, p) => a + p.n, 0))
  })
})

describe('sign-in links from a place card', () => {
  it('carry the place in next, and the signed-in Atlas reads it back as that city', () => {
    const next = teaserNext('London', 'United Kingdom')
    expect(next).toBe('/atlas?city=London%7EUnited+Kingdom')
    expect(safeNextPath(next, '')).toBe(next)
    expect(parseAtlasUrl(next.split('?')[1]).city).toEqual({ city: 'London', country: 'United Kingdom' })

    const signIn = teaserSignInHref('London', 'United Kingdom')
    expect(signIn).toBe(`/auth/login?next=${encodeURIComponent(next)}`)
    expect(new URL(signIn, 'https://x.test').searchParams.get('next')).toBe(next)

    const signUp = teaserSignUpHref('London', 'United Kingdom')
    expect(signUp).toBe(`/auth/signup?next=${encodeURIComponent(next)}`)
    expect(isSafeNext(new URL(signUp, 'https://x.test').searchParams.get('next'))).toBe(true)
  })

  it('a place without a country is carried as the city alone', () => {
    expect(teaserNext('Hong Kong', null)).toBe('/atlas?city=Hong+Kong')
    expect(parseAtlasUrl('city=Hong+Kong').city).toEqual({ city: 'Hong Kong', country: null })
  })

  it('stays a same-site path whatever the place is called (no scheme, no //, no raw spaces or control characters)', () => {
    for (const [city, country] of [
      ['//evil.example', null],
      ['https://evil.example', 'x'],
      ['a\\b', 'c d'],
      ['Line\nBreak', 'Tab\there'],
      ['São Paulo', 'Brasil'],
    ] as [string, string | null][]) {
      const next = new URL(teaserSignInHref(city, country), 'https://x.test').searchParams.get('next')!
      expect(next.startsWith('/atlas?city=')).toBe(true)
      expect(safeNextPath(next, '')).toBe(next)
      const signUpNext = new URL(teaserSignUpHref(city, country), 'https://x.test').searchParams.get('next')!
      expect(signUpNext).toBe(next)
    }
  })

  it('an absurdly long place name falls back to plain /atlas instead of an oversized link', () => {
    const long = 'x'.repeat(5000)
    expect(teaserNext(long, null)).toBe('/atlas')
    expect(teaserSignInHref(long, null)).toBe('/auth/login')
  })

  it('labels a place "<City>, <Country>" or the city alone', () => {
    expect(placeLabel('Paris', 'France')).toBe('Paris, France')
    expect(placeLabel('Hong Kong', null)).toBe('Hong Kong')
  })
})

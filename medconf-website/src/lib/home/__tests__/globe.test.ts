import { describe, expect, it } from 'vitest'
import { EXAMPLE_PLACES, GLOBE_HUB, globeCaption, globeTitle, selectGlobePlaces, type LiveCity } from '../globe'
import { CITY_POINTS } from '../globe-cities'

const c = (city: string, country: string | null, count = 5): LiveCity => ({ city, country, count })

// The live list as home_preview().cities returned it on 23 Dec 2026 (top 15).
const LIVE: LiveCity[] = [
  c('London', 'United Kingdom', 274),
  c('Edinburgh', 'United Kingdom', 45),
  c('Glasgow', 'United Kingdom', 40),
  c('Manchester', 'United Kingdom', 35),
  c('San Diego', 'United States', 34),
  c('Birmingham', 'United Kingdom', 29),
  c('Liverpool', 'United Kingdom', 22),
  c('Lugano', 'Switzerland', 21),
  c('Cambridge', 'United Kingdom', 18),
  c('Berlin', 'Germany', 16),
  c('Chicago', 'United States', 16),
  c('Vienna', 'Austria', 15),
  c('Paris', 'France', 13),
  c('Milan', 'Italy', 12),
  c('Barcelona', 'Spain', 11),
]

describe('route globe places', () => {
  it('draws live cities: hub skipped, at most 3 UK pins, 16 in all, names only where they cannot overlap', () => {
    const more = [c('Honolulu', 'United States'), c('Athens', 'Greece'), c('Boston', 'United States'), c('Copenhagen', 'Denmark'), c('San Francisco', 'United States'), c('Cape Town', 'South Africa')]
    const sel = selectGlobePlaces([...LIVE, ...more])
    expect(sel.example).toBe(false)
    expect(sel.places.map((p) => p.name)).toEqual([
      'Edinburgh', 'Glasgow', 'Manchester', 'San Diego', 'Lugano', 'Berlin', 'Chicago', 'Vienna',
      'Paris', 'Milan', 'Barcelona', 'Honolulu', 'Athens', 'Boston', 'Copenhagen', 'San Francisco',
    ])
    // Europe is too close to the London label; Chicago is 25 degrees from San Diego (they collided in the browser).
    expect(sel.places.filter((p) => p.label).map((p) => p.name)).toEqual(['San Diego', 'Honolulu', 'Athens', 'Boston'])
    expect(globeTitle(sel)).toBe('Routes from London')
    expect(globeCaption(sel)).toMatch(/^Routes from London to cities with upcoming in-person and hybrid events on MediCon: Edinburgh, .* and San Francisco\.$/)
    expect(globeCaption(sel)).not.toMatch(/example/i)
  })

  it('matches on country, so a same-name city in another country gets no pin', () => {
    const sel = selectGlobePlaces([c('Cambridge', 'United States'), c('Boston', 'United Kingdom'), ...LIVE.filter((r) => r.city !== 'Cambridge')])
    expect(sel.places.map((p) => p.name)).not.toContain('Cambridge')
    expect(sel.places.map((p) => p.name)).not.toContain('Boston')
  })

  it('a row with no country is drawn only when the name is unambiguous', () => {
    const sel = selectGlobePlaces([c('Glasgow', null), c('Atlantis', null), c('Berlin', null), c('Vienna', null), c('Paris', null)])
    expect(sel.places.map((p) => p.name)).toEqual(['Glasgow', 'Berlin', 'Vienna', 'Paris'])
  })

  it('falls back to the representative list, labelled as an example, with no or too few cities', () => {
    for (const input of [[], null, undefined, [c('Berlin', 'Germany'), c('Paris', 'France')]]) {
      const sel = selectGlobePlaces(input)
      expect(sel.example).toBe(true)
      expect(sel.places.map((p) => p.name)).toEqual(EXAMPLE_PLACES.map((p) => p.name))
      expect(globeTitle(sel)).toBe('Example routes from London')
    }
  })

  it('ignores malformed rows', () => {
    const rows = [null, { city: 42 }, ...LIVE] as unknown as LiveCity[]
    expect(selectGlobePlaces(rows).places).toHaveLength(11)
  })

  it('every map position is valid, unique and London is the hub', () => {
    expect(GLOBE_HUB.name).toBe('London')
    const keys = new Set<string>()
    for (const p of [...CITY_POINTS, ...EXAMPLE_PLACES.map((e) => ({ ...e, city: e.name, country: 'x' }))]) {
      expect(Math.abs(p.lat)).toBeLessThanOrEqual(90)
      expect(Math.abs(p.lon)).toBeLessThanOrEqual(180)
    }
    for (const p of CITY_POINTS) {
      const k = `${p.city}|${p.country}`
      expect(keys.has(k)).toBe(false)
      keys.add(k)
    }
  })
})

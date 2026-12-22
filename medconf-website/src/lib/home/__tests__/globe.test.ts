import { describe, expect, it } from 'vitest'
import { EXAMPLE_PLACES, GLOBE_HUB, globeCaption, globeTitle, selectGlobePlaces } from '../globe'

describe('route globe places', () => {
  it('falls back to the representative list, marked as an example, when the page has no cities', () => {
    const sel = selectGlobePlaces([])
    expect(sel.example).toBe(true)
    expect(sel.places.map((p) => p.name)).toEqual(EXAMPLE_PLACES.map((p) => p.name))
    expect(globeTitle(sel)).toBe('Example routes from London')
    expect(globeCaption(sel)).toMatch(/^Example routes from London to Salford, Edinburgh, .* and Beijing\.$/)
  })

  it('uses real cities (known coordinates, deduplicated, never the hub) when enough of them match', () => {
    const sel = selectGlobePlaces(['Munich', 'munich ', 'London', 'Barcelona', null, 'Chicago', 'Atlantis', 'Singapore'])
    expect(sel.example).toBe(false)
    expect(sel.places.map((p) => p.name)).toEqual(['Munich', 'Barcelona', 'Chicago', 'Singapore'])
    expect(globeTitle(sel)).toBe('Routes from London')
  })

  it('too few matches is still the labelled example set', () => {
    expect(selectGlobePlaces(['Munich', 'Chicago']).example).toBe(true)
  })

  it('every place has valid coordinates and the hub is London', () => {
    expect(GLOBE_HUB.name).toBe('London')
    for (const p of EXAMPLE_PLACES) {
      expect(Math.abs(p.lat)).toBeLessThanOrEqual(90)
      expect(Math.abs(p.lon)).toBeLessThanOrEqual(180)
    }
  })
})

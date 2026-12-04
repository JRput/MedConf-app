import { readFileSync } from 'node:fs'
import path from 'node:path'
import { describe, expect, it } from 'vitest'
import { COUNTRIES, US_STATES, UK_REGIONS, UNITED_KINGDOM, isCountry, isUkRegion } from '../regions'

// The scraper's JSON is the single source (medconf-scraper/location.py reads it). Vercel only builds this
// folder, so regions.ts carries a copy and this test keeps the two identical (like the degree rule).
const vocab = JSON.parse(
  readFileSync(path.resolve(__dirname, '../../../../../medconf-scraper/data/location_vocab.json'), 'utf8'),
) as { uk_regions: string[]; countries: string[]; us_states: Record<string, string> }

describe('regions.ts mirrors medconf-scraper/data/location_vocab.json', () => {
  it('UK regions are identical and in the same order', () => {
    expect([...UK_REGIONS]).toEqual(vocab.uk_regions)
    expect(UK_REGIONS).toHaveLength(12)
  })
  it('countries are identical', () => {
    expect([...COUNTRIES]).toEqual(vocab.countries)
  })
  it('US states are identical', () => {
    expect([...US_STATES]).toEqual(Object.keys(vocab.us_states))
    expect(US_STATES).toHaveLength(51)
  })
  it('has no duplicates and the UK is a country', () => {
    expect(new Set(COUNTRIES).size).toBe(COUNTRIES.length)
    expect(isCountry(UNITED_KINGDOM)).toBe(true)
  })
  it('type guards reject the non-canonical spellings the data used to hold', () => {
    for (const bad of ['United Kingdom', 'England', 'UK', 'GB', 'international', 'Other', 'North West England', null, undefined]) {
      expect(isUkRegion(bad as string | null | undefined)).toBe(false)
    }
    expect(isUkRegion('Yorkshire and the Humber')).toBe(true)
    expect(isCountry('The Netherlands')).toBe(false)
    expect(isCountry('Netherlands')).toBe(true)
  })
})

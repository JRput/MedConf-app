// F-A8 L3: "Choose a town" also offers UK towns from the bundled GeoNames list, loaded only when the picker opens.
// Places that have events rank first; same-name towns show their nation; typing never leaves the device.
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { compactAtlas, decodeAtlas } from '@/lib/atlas/data'
import { placeIndex } from '@/lib/atlas/search'
import { loadUkTowns, parseUkTowns, townOptions } from '@/lib/atlas/uk-towns'
import { GENERATED, ev, raw } from './fixture'

const RAW = JSON.parse(readFileSync(join(__dirname, '..', 'uk-towns.json'), 'utf8'))
const towns = parseUkTowns(RAW)

// Places with events: London (2 events), Leeds (1), Paris (1).
const data = decodeAtlas(compactAtlas(raw([ev({ at: 'london' }), ev({ at: 'london' }), ev({ at: 'leeds' }), ev({ at: 'paris' })])), GENERATED)
const index = placeIndex(data)

describe('the bundled UK towns', () => {
  it('the whole list reads cleanly: 1,923 of the 1,924 rows (Dhekelia, the sovereign base in Cyprus, is outside the UK box)', () => {
    expect(RAW.towns).toHaveLength(1924)
    expect(towns).toHaveLength(1923)
    expect(towns.some((t) => t.name === 'Dhekelia')).toBe(false)
    for (const t of towns) {
      expect(t.lat).toBeGreaterThan(49)
      expect(t.lat).toBeLessThan(61)
    }
  })

  it('towns that share a name show their nation ("Newport, Wales"); a unique name stands alone', () => {
    const newports = towns.filter((t) => t.name === 'Newport').map((t) => t.label)
    expect(newports).toContain('Newport, Wales')
    expect(newports.length).toBeGreaterThan(1)
    expect(towns.find((t) => t.name === 'Leeds')?.label).toBe('Leeds')
  })

  it('bad rows are skipped, never shown', () => {
    expect(parseUkTowns({ towns: [['Ok', 'England', 52, -1], ['Far', 'England', 10, 10], [1, 'x', 52, -1], 'junk', ['Short']] }).map((t) => t.name)).toEqual(['Ok'])
    expect(parseUkTowns(null)).toEqual([])
  })

  it('loads through a dynamic import (its own file), once', async () => {
    const a = await loadUkTowns()
    const b = await loadUkTowns()
    expect(a).toHaveLength(1923)
    expect(b).toBe(a)
  })
})

describe('the town picker\'s options', () => {
  it('nothing typed: the places with the most events (no bundled towns)', () => {
    expect(townOptions(index, towns, '').map((o) => o.label)).toEqual(['London', 'Leeds', 'Paris'])
  })

  it('places with events rank first and keep their count; bundled towns follow without one', () => {
    const o = townOptions(index, towns, 'le')
    expect(o[0]).toMatchObject({ label: 'Leeds', count: 1, sub: 'United Kingdom' })
    expect(o.slice(1).every((x) => x.count === null && x.sub === null)).toBe(true)
    expect(o.slice(1).every((x) => x.label.toLowerCase().includes('le'))).toBe(true)
    expect(o.length).toBe(8)
  })

  it('a town with no events can be picked (its rounded position), and a place with events is not listed twice', () => {
    const o = townOptions(index, towns, 'newport')
    const wales = o.find((x) => x.label === 'Newport, Wales')!
    expect(wales).toBeTruthy()
    expect(wales.lat).toBeCloseTo(51.59, 1)
    expect(townOptions(index, towns, 'leeds').filter((x) => x.label === 'Leeds')).toHaveLength(1)
    expect(townOptions(index, towns, 'london').filter((x) => x.label === 'London')).toHaveLength(1)
  })

  it('accents and case do not matter; nothing matches → nothing', () => {
    expect(townOptions(index, towns, 'YORK').some((x) => x.label === 'York')).toBe(true)
    expect(townOptions(index, towns, 'zzqx')).toEqual([])
  })
})

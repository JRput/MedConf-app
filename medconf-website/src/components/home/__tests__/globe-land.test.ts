import { describe, expect, it } from 'vitest'
import { LAND_RLE, decodeLand } from '../globe-land'

describe('route globe land mask', () => {
  it('decodes to a full 360 x 180 grid with land and sea', () => {
    const g = decodeLand(LAND_RLE)
    expect(g.length).toBe(360 * 180)
    const land = g.reduce((n, v) => n + (v && v !== 7 ? 1 : 0), 0)
    // roughly 29 % of the Earth's surface is land; a 1-degree grid over-counts the poles
    expect(land / g.length).toBeGreaterThan(0.2)
    expect(land / g.length).toBeLessThan(0.5)
  })

  it('London is land and the mid-Atlantic is sea', () => {
    const g = decodeLand()
    const at = (lon: number, lat: number) => g[Math.floor(90 - lat) * 360 + Math.floor(lon + 180)]
    expect(at(-0.13, 51.51)).toBeGreaterThan(0)
    expect(at(-35, 35)).toBe(0)
  })
})

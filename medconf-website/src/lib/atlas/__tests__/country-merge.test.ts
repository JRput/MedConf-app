// F-A8 H3: western Europe must be readable at the start zoom on desktop widths. Country pins merge by what the START
// view shows: neighbours closer than COUNTRY_MERGE_PX on screen merge, whatever the screen size; phones unchanged.
import { describe, expect, it } from 'vitest'
import { basePadding, countryClusterOptions, fitGlobeZoom } from '@/lib/atlas/camera'
import { COUNTRY_CLUSTER_MAX_ZOOM, COUNTRY_CLUSTER_RADIUS, COUNTRY_MERGE_PX, COUNTRY_ZOOM, HOME_CENTER } from '@/lib/atlas/config'

// MapLibre's default vertical field of view (the camera the Atlas uses).
const FOV = 36.87
const home = (w: number, h: number) => fitGlobeZoom(w, h, basePadding(w), HOME_CENTER[1], FOV)

describe('country pin merging follows the computed start zoom', () => {
  it('the start zooms the review measured: 1280 ≈ 1.9, 1440 ≈ 2.15, 1920 ≈ 2.51, a 390 px phone ≈ 1', () => {
    expect(home(1280, 800)).toBeCloseTo(1.9, 1)
    expect(home(1440, 900)).toBeCloseTo(2.15, 1)
    expect(home(1920, 1080)).toBeCloseTo(2.51, 1)
    expect(home(390, 844)).toBeLessThan(1.3)
  })

  it.each([
    [1280, 800],
    [1440, 900],
    [1920, 1080],
    [2560, 1440],
  ])('%i×%i: neighbours closer than COUNTRY_MERGE_PX on screen at the start view merge', (w, h) => {
    const z = home(w, h)
    const o = countryClusterOptions(w, z)
    // MapLibre draws the start view from tiles of zoom floor(z), whose pixels the view shows 2^(z − floor(z)) larger
    const onScreen = o.clusterRadius * Math.pow(2, z - Math.floor(z))
    expect(Math.abs(onScreen - COUNTRY_MERGE_PX)).toBeLessThan(2)
    // a whole zoom (MapLibre rounds it), covering the start view's tiles, below the country→city hand-over
    expect(Number.isInteger(o.clusterMaxZoom)).toBe(true)
    expect(o.clusterMaxZoom).toBeGreaterThanOrEqual(Math.min(Math.floor(z), Math.ceil(COUNTRY_ZOOM) - 1))
    expect(o.clusterMaxZoom).toBeLessThan(COUNTRY_ZOOM)
    expect(o.clusterRadius).toBeGreaterThan(COUNTRY_CLUSTER_RADIUS)
  })

  it('1440×900 (the review\'s failing view) merges about 2.5 times wider than before', () => {
    const o = countryClusterOptions(1440, home(1440, 900))
    expect(o.clusterRadius).toBeGreaterThanOrEqual(55)
    expect(o.clusterMaxZoom).toBe(2)
  })

  it('phones keep today\'s values (their start view already reads cleanly)', () => {
    for (const [w, h] of [[390, 844], [375, 667], [320, 568], [640, 900]])
      expect(countryClusterOptions(w, home(w, h))).toEqual({ clusterRadius: COUNTRY_CLUSTER_RADIUS, clusterMaxZoom: COUNTRY_CLUSTER_MAX_ZOOM })
    expect(countryClusterOptions(1440, Number.NaN)).toEqual({ clusterRadius: COUNTRY_CLUSTER_RADIUS, clusterMaxZoom: COUNTRY_CLUSTER_MAX_ZOOM })
  })

  it('the map sets these on the country source and re-sets them (with cluster: true) when the screen size changes', async () => {
    const { readFileSync } = await import('node:fs')
    const { join } = await import('node:path')
    const map = readFileSync(join(__dirname, '..', '..', '..', 'components', 'atlas', 'AtlasMap.tsx'), 'utf8')
    expect(map).toContain('clusterRadius: merge.clusterRadius, clusterMaxZoom: merge.clusterMaxZoom')
    expect(map).toContain('setClusterOptions({ cluster: true, ...next })')
    expect(map).not.toMatch(/COUNTRY_CLUSTER_(RADIUS|MAX_ZOOM)/)
  })
})

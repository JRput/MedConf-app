// Near me distance maths (miles by default, km switch), radius ring and nearest-first grouping.
import { describe, expect, it } from 'vitest'
import { compactAtlas, decodeAtlas } from '@/lib/atlas/data'
import { placeEvents } from '@/lib/atlas/group'
import {
  MI_TO_KM,
  RADII,
  circlePolygon,
  coarse,
  distanceWords,
  haversineMi,
  milesTo,
  NEAR_GRID_DEG,
  NEAR_MAX_ZOOM,
  nearCameraTarget,
  nearEventCount,
  nearGroups,
  radiusChip,
  radiusWords,
  ringZoom,
} from '@/lib/atlas/distance'
import { GENERATED, PLACES, ev, raw, session } from './fixture'

describe('distance', () => {
  it('haversine: London–Paris about 213 miles / 344 km, zero to itself, symmetric', () => {
    const { london, paris } = PLACES
    const mi = haversineMi(london.lat, london.lon, paris.lat, paris.lon)
    expect(mi).toBeGreaterThan(210)
    expect(mi).toBeLessThan(216)
    expect(milesTo('km', mi)).toBeCloseTo(mi * MI_TO_KM, 6)
    expect(milesTo('km', mi)).toBeGreaterThan(340)
    expect(milesTo('km', mi)).toBeLessThan(347)
    expect(haversineMi(london.lat, london.lon, london.lat, london.lon)).toBe(0)
    expect(haversineMi(paris.lat, paris.lon, london.lat, london.lon)).toBeCloseTo(mi, 9)
  })

  it('words are "about" and coarser the further away', () => {
    expect(distanceWords(3, 'mi')).toBe('under 5 miles')
    expect(distanceWords(3.5, 'km')).toBe('about 5 km')
    expect(distanceWords(2, 'km')).toBe('under 5 km')
    expect(distanceWords(41.7, 'mi')).toBe('about 40 miles')
    expect(distanceWords(41.7, 'km')).toBe('about 65 km')
    expect(distanceWords(213.4, 'mi')).toBe('about 210 miles')
    expect(distanceWords(3456, 'mi')).toBe('about 3,500 miles')
  })

  it('radius chips: miles, km (rounded to 5) and Anywhere', () => {
    expect(RADII).toEqual([25, 50, 100, 250, null])
    expect(RADII.map((r) => radiusChip(r, 'mi'))).toEqual(['25 mi', '50 mi', '100 mi', '250 mi', 'Anywhere'])
    expect(RADII.map((r) => radiusChip(r, 'km'))).toEqual(['40 km', '80 km', '160 km', '400 km', 'Anywhere'])
    expect(radiusWords(50, 'mi')).toBe('50 miles')
    expect(radiusWords(null, 'km')).toBe('Anywhere')
  })

  it('places within the radius, nearest first; events counted once', () => {
    const c = ev({ at: 'leeds', type: 'course' })
    const d = decodeAtlas(
      compactAtlas(raw([ev({ at: 'london' }), ev({ at: 'paris' }), ev({ at: 'leeds' }), c], [session(c.id, 'london'), session(c.id, 'leeds')])),
      GENERATED
    )
    const p = placeEvents(d)
    const near = { lat: 51.5, lon: -0.12 }
    const g50 = nearGroups(p, near, 50)
    expect(g50.map((g) => g.city.place.city)).toEqual(['London'])
    const g250 = nearGroups(p, near, 250)
    expect(g250.map((g) => g.city.place.city)).toEqual(['London', 'Leeds', 'Paris'])
    expect(g250.every((g, i) => i === 0 || g.miles >= g250[i - 1].miles)).toBe(true)
    // London 2 (one event + the course), Leeds 2 (one event + the course), Paris 1: 4 distinct events, not 5
    expect(nearEventCount(g250)).toBe(4)
    expect(nearGroups(p, near, null)).toHaveLength(3)
  })

  it('ring: a closed circle of the right radius; zoom about 7 for 50 miles on a laptop', () => {
    const ring = circlePolygon(51.5, -0.12, 50)
    const pts = ring.geometry.coordinates[0]
    expect(pts).toHaveLength(129)
    expect(pts[0][0]).toBeCloseTo(pts[128][0], 9)
    for (const [lon, lat] of pts.filter((_, i) => i % 16 === 0)) expect(haversineMi(51.5, -0.12, lat, lon)).toBeCloseTo(50, 3)
    // 1440 × 900 with the panel open: free area 936 × 672 px → ring radius 318 px
    const z = ringZoom(51.5, 50, 318)
    expect(z).toBeGreaterThan(6.5)
    expect(z).toBeLessThan(7.8)
    expect(ringZoom(51.5, 250, 318)).toBeLessThan(z)
    expect(ringZoom(51.5, null, 318)).toBe(5)
  })

  it('a device position is kept coarse (about 1 km)', () => {
    expect(coarse({ lat: 51.507412, lon: -0.127812 })).toEqual({ lat: 51.51, lon: -0.13 })
  })

  it('Near me camera: centred on the 0.25° grid (≈ 25 km), never deeper than zoom 9; the ring around the TRUE point still fits', () => {
    const points = [
      { lat: 53.4808, lon: -2.2426 }, // Manchester
      { lat: 51.51, lon: -0.13 },
      { lat: -33.87, lon: 151.21 },
      { lat: 40.71, lon: -74.01 },
      { lat: 64.15, lon: -21.94 },
      { lat: 0.01, lon: 179.99 },
      { lat: -0.12, lon: -0.12 },
    ]
    const onGrid = (v: number) => Math.abs(v / NEAR_GRID_DEG - Math.round(v / NEAR_GRID_DEG)) < 1e-9
    for (const p of points) {
      for (const r of [25, 50, 100, 250, null]) {
        for (const px of [60, 140, 318, 600]) {
          const t = nearCameraTarget(p, r, px)
          expect(onGrid(t.center[0]) && onGrid(t.center[1])).toBe(true)
          expect(t.center[0]).toBeGreaterThanOrEqual(-180)
          expect(t.center[0]).toBeLessThanOrEqual(180)
          expect(t.zoom).toBeLessThanOrEqual(NEAR_MAX_ZOOM)
          expect(Math.abs(t.center[1] - p.lat)).toBeLessThanOrEqual(NEAR_GRID_DEG / 2 + 1e-9)
          if (r != null) {
            // the ring around the true point fits the ring the zoom was chosen for around the grid point
            const offset = haversineMi(t.center[1], t.center[0], p.lat, p.lon)
            expect(t.zoom).toBeLessThanOrEqual(Math.min(NEAR_MAX_ZOOM, ringZoom(t.center[1], r + offset, px)) + 1e-9)
          }
        }
      }
    }
    // Manchester: never the visitor's own point
    const m = nearCameraTarget({ lat: 53.4808, lon: -2.2426 }, 50, 318)
    expect(m.center).toEqual([-2.25, 53.5])
    // a tiny ring on a big screen would dive past street level: capped
    expect(nearCameraTarget({ lat: 51.5, lon: 0 }, 25, 2000).zoom).toBe(NEAR_MAX_ZOOM)
  })
})

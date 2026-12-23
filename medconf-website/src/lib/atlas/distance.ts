// Near me distance maths (pure). Distances are measured to each CITY centre (pins are city-level), so every reading is
// "about": "under 5 miles", "about 40 miles". Miles by default with a km switch (owner's answer, plan §11).
//
// Privacy: the Near me point lives only in React state while the page is open. Nothing here stores it, sends it or
// writes it to the URL (lib/atlas/url.ts has no field for it; a guard test checks the Atlas code never touches storage).

import type { CityGroup, NearPoint, Placements } from '@/lib/atlas/group'

export const MI_TO_KM = 1.609344
const EARTH_RADIUS_MI = 3958.8
const RAD = Math.PI / 180

export type Units = 'mi' | 'km'

/** Radius chips, in miles; null = Anywhere. */
export const RADII: readonly (number | null)[] = [25, 50, 100, 250, null]
export const DEFAULT_RADIUS = 50

/** Great-circle distance in miles. */
export function haversineMi(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const dLat = (lat2 - lat1) * RAD
  const dLon = (lon2 - lon1) * RAD
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * RAD) * Math.cos(lat2 * RAD) * Math.sin(dLon / 2) ** 2
  return 2 * EARTH_RADIUS_MI * Math.asin(Math.min(1, Math.sqrt(a)))
}

export function milesTo(units: Units, miles: number): number {
  return units === 'km' ? miles * MI_TO_KM : miles
}

const fmt = (n: number) => n.toLocaleString('en-GB')

/** "under 5 miles", "about 40 miles", "about 120 km", "about 1,300 miles". Rounded the coarser the further away. */
export function distanceWords(miles: number, units: Units): string {
  const v = milesTo(units, miles)
  const u = units === 'km' ? 'km' : 'miles'
  if (v < 5) return `under 5 ${u}`
  const r = v < 100 ? Math.round(v / 5) * 5 : v < 1000 ? Math.round(v / 10) * 10 : Math.round(v / 100) * 100
  return `about ${fmt(r)} ${u}`
}

/** A radius in the chosen unit, rounded to 5 km in km ("40 km"); null = Anywhere. */
function radiusValue(r: number, units: Units): string {
  return units === 'km' ? `${Math.round((r * MI_TO_KM) / 5) * 5} km` : `${r}`
}

/** Chip text: "50 mi" / "80 km" / "Anywhere". */
export function radiusChip(r: number | null, units: Units): string {
  if (r == null) return 'Anywhere'
  return units === 'km' ? radiusValue(r, units) : `${r} mi`
}

/** Sentence text: "50 miles" / "80 km" / "Anywhere". */
export function radiusWords(r: number | null, units: Units): string {
  if (r == null) return 'Anywhere'
  return units === 'km' ? radiusValue(r, units) : `${r} miles`
}

export interface NearGroup {
  city: CityGroup
  miles: number
}

/** Places within the radius (all when null), nearest first, bigger first on a tie. */
export function nearGroups(p: Placements, near: NearPoint, radiusMi: number | null): NearGroup[] {
  const out: NearGroup[] = []
  for (const city of p.cities.values()) {
    const miles = haversineMi(near.lat, near.lon, city.place.lat, city.place.lon)
    if (radiusMi == null || miles <= radiusMi + 0.01) out.push({ city, miles })
  }
  return out.sort((a, b) => a.miles - b.miles || b.city.total - a.city.total || a.city.place.city.localeCompare(b.city.place.city))
}

/** Distinct events inside the radius (a course in two nearby towns counts once). */
export function nearEventCount(groups: readonly NearGroup[]): number {
  const ids = new Set<number>()
  for (const g of groups) for (const e of g.city.events) ids.add(e)
  return ids.size
}

/** A circle of `miles` around a point as a GeoJSON polygon (128 steps), for the radius ring. */
export function circlePolygon(lat: number, lon: number, miles: number) {
  const d = miles / EARTH_RADIUS_MI
  const la = lat * RAD, lo = lon * RAD
  const pts: [number, number][] = []
  for (let i = 0; i <= 128; i++) {
    const b = (i / 128) * 2 * Math.PI
    const la2 = Math.asin(Math.sin(la) * Math.cos(d) + Math.cos(la) * Math.sin(d) * Math.cos(b))
    const lo2 = lo + Math.atan2(Math.sin(b) * Math.sin(d) * Math.cos(la), Math.cos(d) - Math.sin(la) * Math.sin(la2))
    pts.push([lo2 / RAD, la2 / RAD])
  }
  return { type: 'Feature' as const, properties: {}, geometry: { type: 'Polygon' as const, coordinates: [pts] } }
}

/**
 * Zoom at which a ring of `miles` fills `ringPx` pixels of radius at this latitude (Web Mercator, 512 px tiles).
 * Capped so a tiny radius never dives into street level. Anywhere (null) keeps the approved ~zoom 7 look.
 */
export function ringZoom(lat: number, miles: number | null, ringPx: number): number {
  if (miles == null) return 5
  const metres = miles * 1609.344
  const mppAtZ0 = (40075016.686 * Math.cos(lat * RAD)) / 512
  return Math.max(2, Math.min(9.5, Math.log2((mppAtZ0 * Math.max(60, ringPx)) / metres)))
}

/**
 * Near me's camera never centres on the visitor's own point: the map service sees which tiles are loaded, so the
 * camera goes to the point ROUNDED to a 0.25° grid (about 25 km) and never deeper than zoom 9 (F-ATLAS finding 3).
 * The "You" dot, the ring and every distance still use the true point, drawn on the device only.
 */
export const NEAR_GRID_DEG = 0.25
export const NEAR_MAX_ZOOM = 9

export function snapToGrid(v: number, step = NEAR_GRID_DEG): number {
  const s = Math.round(v / step) * step
  return Object.is(s, -0) ? 0 : s
}

/**
 * Camera for Near me: centre on the grid point, zoom so the whole ring around the TRUE point fits a ring of `ringPx`
 * around the grid point (the radius grows by the grid offset), capped at NEAR_MAX_ZOOM.
 */
export function nearCameraTarget(near: NearPoint, radiusMi: number | null, ringPx: number): { center: [number, number]; zoom: number } {
  const lat = Math.max(-85, Math.min(85, snapToGrid(near.lat)))
  let lon = snapToGrid(near.lon)
  if (lon > 180) lon -= 360
  if (lon < -180) lon += 360
  const offset = haversineMi(lat, lon, near.lat, near.lon)
  const zoom = Math.min(NEAR_MAX_ZOOM, ringZoom(lat, radiusMi == null ? null : radiusMi + offset, ringPx))
  return { center: [lon, lat], zoom }
}

/** A coarse copy of a device position (2 decimal places, about 1 km): the Atlas never needs more. */
export function coarse(p: NearPoint): NearPoint {
  return { lat: Math.round(p.lat * 100) / 100, lon: Math.round(p.lon * 100) / 100 }
}

// Where events go on the map, and the numbers on the pins. Pure.
//
// Rules (ATLAS-B1 §6; recorded in the report):
//  - Online events are counted, never pinned (B2 lists them).
//  - A course with upcoming sessions is placed at EACH session city (one count per event per city: three sessions
//    in Leeds count once in Leeds). Otherwise an event sits at its own city.
//  - An in-person / hybrid / format-unknown event with no position is counted as unplaced, never pinned at 0,0.
//  - A pin's number is the count of events placed there (never the number of cities). Every pin, cluster and
//    country number is a sum of these per-city counts, so the numbers on screen add up to `pinTotal` for any filter.

import type { AtlasData, AtlasEvent, AtlasPlace, AtlasSession } from '@/lib/atlas/data'
import { bestStatus, emptyCounts, type PinStatus, type StatusCounts } from '@/lib/atlas/status'

export interface CityGroup extends StatusCounts {
  key: string
  place: AtlasPlace & { lat: number; lon: number }
  total: number
  /** event indices placed here, by start date then name */
  events: number[]
}

export interface CountryGroup extends StatusCounts {
  key: string
  /** the country's name, or the city's name when the place has no country */
  label: string
  total: number
  cities: CityGroup[]
  /** count-weighted centre of the country's placed cities (on the sphere) */
  lat: number
  lon: number
}

export interface Placements {
  cities: Map<string, CityGroup>
  countries: Map<string, CountryGroup>
  /** sum of every pin's number (= sum over events of the distinct places each is pinned at) */
  pinTotal: number
  /** events pinned at least once */
  placedEvents: number
  /** online events that passed the filter (counted, not pinned) */
  online: number
  /** in-person / hybrid / unknown-format events without a position */
  unplaced: number
}

export interface PlaceOptions {
  /** which events count (filters). Default: all. */
  include?: (e: AtlasEvent) => boolean
  /** which course sessions count (e.g. a month filter). Default: all upcoming sessions. */
  includeSession?: (s: AtlasSession) => boolean
}

const isPlaced = (p: AtlasPlace | undefined): p is AtlasPlace & { lat: number; lon: number } =>
  !!p && p.lat !== null && p.lon !== null

export function isOnline(e: AtlasEvent): boolean {
  return e.format === 'online'
}

/** The distinct place indices an event is pinned at (empty: online or unplaced). */
export function placesForEvent(data: AtlasData, e: AtlasEvent, includeSession?: (s: AtlasSession) => boolean): number[] {
  if (isOnline(e)) return []
  const fromSessions = new Set<number>()
  let hasPlacedSessions = false
  for (const si of e.sessions) {
    const s = data.sessions[si]
    if (!s || !isPlaced(data.places[s.place])) continue
    hasPlacedSessions = true
    if (!includeSession || includeSession(s)) fromSessions.add(s.place)
  }
  if (hasPlacedSessions) return [...fromSessions]
  return e.place !== null && isPlaced(data.places[e.place]) ? [e.place] : []
}

/** True when the event could be pinned with no filter on its sessions. */
export function hasAnyPlace(data: AtlasData, e: AtlasEvent): boolean {
  if (e.place !== null && isPlaced(data.places[e.place])) return true
  return e.sessions.some((si) => {
    const s = data.sessions[si]
    return !!s && isPlaced(data.places[s.place])
  })
}

export function countryKeyOf(place: AtlasPlace): string {
  return place.country ? `c:${place.country}` : `x:${place.city}`
}

export function placeEvents(data: AtlasData, opts: PlaceOptions = {}): Placements {
  const cities = new Map<string, CityGroup>()
  let pinTotal = 0, placedEvents = 0, online = 0, unplaced = 0

  for (const e of data.events) {
    if (opts.include && !opts.include(e)) continue
    if (isOnline(e)) {
      online++
      continue
    }
    const at = placesForEvent(data, e, opts.includeSession)
    if (!at.length) {
      // a course whose sessions are all filtered out is simply not on the map for this filter
      if (!hasAnyPlace(data, e)) unplaced++
      continue
    }
    placedEvents++
    for (const pi of at) {
      const place = data.places[pi] as AtlasPlace & { lat: number; lon: number }
      let g = cities.get(place.key)
      if (!g) {
        g = { key: place.key, place, total: 0, events: [], ...emptyCounts() }
        cities.set(place.key, g)
      }
      g.total++
      g[e.status]++
      g.events.push(e.idx)
      pinTotal++
    }
  }

  const byStart = (a: number, b: number) => {
    const A = data.events[a], B = data.events[b]
    return (A.start ?? '9999').localeCompare(B.start ?? '9999') || A.name.localeCompare(B.name) || A.id - B.id
  }
  for (const g of cities.values()) g.events.sort(byStart)

  return { cities, countries: groupCountries(cities.values()), pinTotal, placedEvents, online, unplaced }
}

const RAD = Math.PI / 180

export function groupCountries(cities: Iterable<CityGroup>): Map<string, CountryGroup> {
  const acc = new Map<string, CountryGroup & { x: number; y: number; z: number }>()
  for (const c of cities) {
    const key = countryKeyOf(c.place)
    let k = acc.get(key)
    if (!k) {
      k = { key, label: c.place.country ?? c.place.city, total: 0, cities: [], lat: 0, lon: 0, x: 0, y: 0, z: 0, ...emptyCounts() }
      acc.set(key, k)
    }
    k.total += c.total
    k.closing += c.closing
    k.open += c.open
    k.none += c.none
    k.closed += c.closed
    k.cities.push(c)
    const la = c.place.lat * RAD, lo = c.place.lon * RAD
    k.x += c.total * Math.cos(la) * Math.cos(lo)
    k.y += c.total * Math.cos(la) * Math.sin(lo)
    k.z += c.total * Math.sin(la)
  }
  const out = new Map<string, CountryGroup>()
  for (const { x, y, z, ...k } of acc.values()) {
    k.lon = Math.atan2(y, x) / RAD
    k.lat = Math.atan2(z, Math.hypot(x, y)) / RAD
    k.cities.sort((a, b) => b.total - a.total || a.place.city.localeCompare(b.place.city))
    out.set(k.key, k)
  }
  return out
}

/* ------------------------------------------------------------------ GeoJSON for the map sources */

export interface PinProps extends StatusCounts {
  key: string
  label: string
  total: number
  /** number of cities behind the pin (country pins) */
  cities: number
}

export interface PinFeature {
  type: 'Feature'
  geometry: { type: 'Point'; coordinates: [number, number] }
  properties: PinProps
}

export interface PinCollection {
  type: 'FeatureCollection'
  features: PinFeature[]
}

const counts = (c: StatusCounts): StatusCounts => ({ closing: c.closing, open: c.open, none: c.none, closed: c.closed })

export function cityFeatures(p: Placements): PinCollection {
  const features: PinFeature[] = []
  for (const c of p.cities.values()) {
    features.push({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [c.place.lon, c.place.lat] },
      properties: { key: c.key, label: c.place.city, total: c.total, cities: 1, ...counts(c) },
    })
  }
  return { type: 'FeatureCollection', features }
}

export function countryFeatures(p: Placements): PinCollection {
  const features: PinFeature[] = []
  for (const k of p.countries.values()) {
    features.push({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [k.lon, k.lat] },
      properties: { key: k.key, label: k.label, total: k.total, cities: k.cities.length, ...counts(k) },
    })
  }
  return { type: 'FeatureCollection', features }
}

/** The colour of a group of pins. */
export function groupStatus(c: StatusCounts): PinStatus {
  return bestStatus(c)
}

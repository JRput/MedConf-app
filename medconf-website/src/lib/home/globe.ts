// src/lib/home/globe.ts
//
// Places for the hero's route globe. Since migration 20261223000000, home_preview().cities lists the cities with the
// most live, upcoming, in-person or hybrid events; the globe draws routes from London to those it has a map position
// for (globe-cities.ts). Only if that list is missing or too short (an older database, the fixture) does it fall back
// to the fixed representative set below, and then the title and caption say "Example routes".

import { CITY_POINTS, type CityPoint } from './globe-cities'

export interface GlobePlace {
  name: string
  lon: number
  lat: number
  /** Draw the city name next to its pin on large globes. */
  label?: boolean
}

export const GLOBE_HUB: GlobePlace = { name: 'London', lon: -0.13, lat: 51.51 }

/** The mockup's representative list (UK, European and long-haul congress cities). */
export const EXAMPLE_PLACES: readonly GlobePlace[] = [
  { name: 'Salford', lon: -2.29, lat: 53.49 },
  { name: 'Edinburgh', lon: -3.19, lat: 55.95 },
  { name: 'Amsterdam', lon: 4.9, lat: 52.37 },
  { name: 'Munich', lon: 11.58, lat: 48.14 },
  { name: 'Barcelona', lon: 2.17, lat: 41.39, label: true },
  { name: 'Gothenburg', lon: 11.97, lat: 57.71, label: true },
  { name: 'Bucharest', lon: 26.1, lat: 44.43, label: true },
  { name: 'Chicago', lon: -87.63, lat: 41.88, label: true },
  { name: 'Singapore', lon: 103.82, lat: 1.35, label: true },
  { name: 'Hong Kong', lon: 114.17, lat: 22.32, label: true },
  { name: 'Beijing', lon: 116.4, lat: 39.9, label: true },
]

export interface GlobeSelection {
  places: GlobePlace[]
  /** True when the places are the representative list, not cities from live data. */
  example: boolean
}

/** One row of home_preview().cities. */
export interface LiveCity {
  city: string
  country: string | null
  count: number
}

const norm = (x: string | null | undefined) => (x ?? '').trim().toLowerCase()

function pointFor(city: string, country: string | null): CityPoint | null {
  const sameName = CITY_POINTS.filter((p) => norm(p.city) === norm(city))
  if (country) return sameName.find((p) => norm(p.country) === norm(country)) ?? null
  // No country on the row: only an unambiguous name gets a pin.
  return sameName.length === 1 ? sameName[0] : null
}

/** Great-circle distance in degrees. */
function arcDeg(a: { lat: number; lon: number }, b: { lat: number; lon: number }): number {
  const r = Math.PI / 180
  const c =
    Math.sin(a.lat * r) * Math.sin(b.lat * r) + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.cos((a.lon - b.lon) * r)
  return Math.acos(Math.min(1, Math.max(-1, c))) / r
}

/** Names never overlap: in rank order, a place outside the UK gets its name only when it is at least HUB_GAP degrees
 *  from London and LABEL_GAP degrees from every place already named. Europe sits too close to the London label at
 *  globe scale, and San Diego/Chicago (25 degrees apart) collided near the globe's edge in the browser. */
const HUB_GAP = 18
const LABEL_GAP = 30

function withLabels(places: GlobePlace[]): GlobePlace[] {
  const named: GlobePlace[] = []
  return places.map((p) => {
    const uk = CITY_POINTS.some((c) => c.country === 'United Kingdom' && c.city === p.name && c.lat === p.lat)
    if (uk || arcDeg(GLOBE_HUB, p) < HUB_GAP || named.some((n) => arcDeg(n, p) < LABEL_GAP)) return p
    named.push(p)
    return { ...p, label: true }
  })
}

/** UK pins sit right next to the London hub; a few show the home routes, the rest of the globe shows the reach. */
const MAX_PLACES = 16
const MAX_UK = 3

/**
 * Pick the globe's places from live cities (ordered by event count, most first): London is the hub, so it is
 * skipped; a city without a map position is skipped; at most MAX_UK UK cities; up to MAX_PLACES in all. Fewer than
 * `min` matches (no data, an older database) falls back to the representative list, marked as an example.
 * Names are drawn only where they cannot overlap (withLabels).
 */
export function selectGlobePlaces(cities: ReadonlyArray<LiveCity> | null | undefined = [], min = 4): GlobeSelection {
  const places: GlobePlace[] = []
  const seen = new Set<string>()
  let uk = 0
  for (const row of cities ?? []) {
    if (places.length >= MAX_PLACES) break
    if (!row || typeof row.city !== 'string') continue
    const p = pointFor(row.city, row.country)
    if (!p) continue
    const key = `${norm(p.city)}|${norm(p.country)}`
    if (seen.has(key) || norm(p.city) === norm(GLOBE_HUB.name)) continue
    const isUk = p.country === 'United Kingdom'
    if (isUk && uk >= MAX_UK) continue
    seen.add(key)
    if (isUk) uk++
    places.push({ name: p.city, lon: p.lon, lat: p.lat })
  }
  if (places.length >= min) return { places: withLabels(places), example: false }
  return { places: [...EXAMPLE_PLACES], example: true }
}

function listOf(names: string[]): string {
  if (names.length <= 1) return names.join('')
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
}

/** Visible title above the globe. */
export function globeTitle(sel: GlobeSelection): string {
  return sel.example ? 'Example routes from London' : 'Routes from London'
}

/** Text alternative for the globe (the figure's caption: visible without scripts, visually hidden with them). */
export function globeCaption(sel: GlobeSelection): string {
  const names = listOf(sel.places.map((p) => p.name))
  return sel.example
    ? `Example routes from London to ${names}.`
    : `Routes from London to cities with upcoming in-person and hybrid events on MediCon: ${names}.`
}

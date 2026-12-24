// The public Atlas teaser's data (pure). A signed-out visitor receives ONLY public.atlas_preview(): one row per pinned
// place (city, country, rounded position, number of upcoming events there) and three totals. No event names, ids,
// dates, fees, CPD or abstract status ever reach the teaser (migration 20261224000000_atlas_preview.sql).
//
// The teaser reuses the signed-in engine (components/atlas/AtlasMap.tsx), so the preview is shaped into the same
// AtlasData / Placements the engine draws, with two differences:
//   - there are no events: every place carries only its count, and AtlasData.events is empty;
//   - every count sits in one status ('open'), so every pin takes the one brand colour (status is signed-in
//     information) and AtlasMap's teaser mode never shows a status line.
// Pin numbers follow the signed-in rules exactly: a number is the events at that place, clusters and country pins
// add them up, so a course running in several towns appears at each (sum of pins >= distinct placed events).

import type { AtlasData, AtlasPlace } from '@/lib/atlas/data'
import { groupCountries, type CityGroup, type Placements } from '@/lib/atlas/group'
import { cityParam } from '@/lib/atlas/url'
import { loginHrefFor, MAX_NEXT_LENGTH } from '@/lib/auth/gate'
import { signUpHref } from '@/lib/auth/urls'

export interface AtlasPreviewPlace {
  city: string
  country: string | null
  lat: number
  lon: number
  /** upcoming events pinned at this place */
  n: number
}

/** What the teaser page passes to the client: places and counts, nothing else. */
export interface AtlasPreview {
  places: AtlasPreviewPlace[]
  /** distinct events pinned at least once */
  placed: number
  /** online events (counted, never pinned) */
  online: number
  /** in-person / hybrid events with no place yet */
  unplaced: number
}

/** More rows than the function can return today (≈ 330); anything beyond is dropped, never rendered. */
export const MAX_PREVIEW_PLACES = 5000
const MAX_TEXT = 120

const text = (v: unknown): string | null => {
  if (typeof v !== 'string') return null
  const t = v.trim()
  return t ? t.slice(0, MAX_TEXT) : null
}
const count = (v: unknown): number | null => (typeof v === 'number' && Number.isInteger(v) && v >= 0 ? v : null)
const coord = (v: unknown, max: number): number | null =>
  typeof v === 'number' && Number.isFinite(v) && Math.abs(v) <= max ? Math.round(v * 100) / 100 : null

/**
 * Reads the atlas_preview() result defensively and keeps ONLY the known fields (an extra column added to the function
 * later would not reach the page). Rows without a city, a position or a positive count are dropped. Returns null
 * when the shape is not the expected one at all.
 */
export function parseAtlasPreview(raw: unknown): AtlasPreview | null {
  if (!raw || typeof raw !== 'object') return null
  const r = raw as Record<string, unknown>
  if (!Array.isArray(r.places)) return null
  const placed = count(r.placed), online = count(r.online), unplaced = count(r.unplaced)
  if (placed === null || online === null || unplaced === null) return null
  const places: AtlasPreviewPlace[] = []
  for (const row of r.places.slice(0, MAX_PREVIEW_PLACES)) {
    if (!row || typeof row !== 'object') continue
    const p = row as Record<string, unknown>
    const city = text(p.city), lat = coord(p.lat, 90), lon = coord(p.lon, 180), n = count(p.n)
    if (!city || lat === null || lon === null || !n) continue
    places.push({ city, country: text(p.country), lat, lon, n })
  }
  return { places, placed, online, unplaced }
}

/** The engine's data shape: places only (key "p<index>"), no events, no sessions. */
export function teaserData(preview: AtlasPreview): AtlasData {
  const places: AtlasPlace[] = preview.places.map((p, idx) => ({ idx, key: `p${idx}`, city: p.city, country: p.country, lat: p.lat, lon: p.lon }))
  return { generated: '', places, events: [], sessions: [] }
}

/** The pins: one city group per place with its count, country pins summed from them. */
export function teaserPlacements(preview: AtlasPreview, data: AtlasData = teaserData(preview)): Placements {
  const cities = new Map<string, CityGroup>()
  let pinTotal = 0
  preview.places.forEach((p, idx) => {
    const place = data.places[idx] as AtlasPlace & { lat: number; lon: number }
    cities.set(place.key, { key: place.key, place, total: p.n, events: [], closing: 0, open: p.n, none: 0, closed: 0 })
    pinTotal += p.n
  })
  return {
    cities,
    countries: groupCountries(cities.values()),
    pinTotal,
    placedEvents: preview.placed,
    online: preview.online,
    unplaced: preview.unplaced,
  }
}

export interface TeaserTotals {
  events: number
  /** the sum of the pin numbers (a course in three towns is one event, three listings) */
  listings: number
  places: number
  countries: number
  online: number
  /** in-person / hybrid events with no place yet (counted, not pinned) */
  unplaced: number
}

/**
 * "1,192 events · 1,453 place listings", "333 places · 52 countries", "+595 online", "N without a place yet" (places
 * without a country are not countries). Every number comes from atlas_preview() itself: nothing new is fetched.
 */
export function teaserTotals(preview: AtlasPreview): TeaserTotals {
  const countries = new Set<string>()
  let listings = 0
  for (const p of preview.places) {
    if (p.country) countries.add(p.country)
    listings += p.n
  }
  return { events: preview.placed, listings, places: preview.places.length, countries: countries.size, online: preview.online, unplaced: preview.unplaced }
}

/** Where a visitor lands after signing in from a place's card: the signed-in Atlas with that place open. */
export function teaserNext(city: string, country: string | null): string {
  const qs = new URLSearchParams({ city: cityParam({ city, country }) }).toString()
  const next = `/atlas?${qs}`
  return encodeURIComponent(next).length <= MAX_NEXT_LENGTH ? next : '/atlas'
}

/** "Sign in to see them": /auth/login?next=/atlas?city=<City>~<Country>, validated by safeNextPath. */
export function teaserSignInHref(city: string, country: string | null): string {
  // loginHrefFor builds the same `next` as teaserNext and drops it when unsafe or oversized.
  return loginHrefFor('/atlas', { city: cityParam({ city, country }) })
}

/** "Create a free account": /auth/signup?next=<same place>, validated by isSafeNext (dropped when unsafe). */
export function teaserSignUpHref(city: string, country: string | null): string {
  return signUpHref(teaserNext(city, country))
}

/** "<City>, <Country>" (or the city alone). */
export function placeLabel(city: string, country: string | null): string {
  return country ? `${city}, ${country}` : city
}

/** One entry of the teaser's Places list (the keyboard / screen-reader route to every place, F-ATLAS-P2 #3). */
export interface TeaserPlaceItem {
  key: string
  city: string
  country: string | null
  n: number
  /** "London, United Kingdom, 297 upcoming events": the button's accessible name */
  label: string
}

/** "297 upcoming events" / "1 upcoming event". */
export function upcomingEvents(n: number): string {
  return `${n.toLocaleString('en-GB')} upcoming ${n === 1 ? 'event' : 'events'}`
}

/** Every pinned place, largest first; equal counts by city, then country (a stable, total order). */
export function teaserPlaceList(placements: Placements): TeaserPlaceItem[] {
  const out: TeaserPlaceItem[] = []
  for (const g of placements.cities.values()) {
    const { city, country } = g.place
    out.push({ key: g.key, city, country: country ?? null, n: g.total, label: `${placeLabel(city, country ?? null)}, ${upcomingEvents(g.total)}` })
  }
  return out.sort(
    (a, b) =>
      b.n - a.n ||
      a.city.localeCompare(b.city, 'en-GB', { sensitivity: 'base' }) ||
      (a.country ?? '').localeCompare(b.country ?? '', 'en-GB', { sensitivity: 'base' }) ||
      a.key.localeCompare(b.key)
  )
}

/** The hover hint on a teaser city pin: says what a click leads to (a sign-in card), not "details". */
export function teaserTipHint(n: number): string {
  return n === 1 ? 'Sign in to see it' : 'Sign in to see them'
}

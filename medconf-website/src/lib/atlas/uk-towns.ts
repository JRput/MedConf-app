// "Choose a town" (Near me) also offers UK towns that have no events yet (plan §4, F-A8 L3), from a list bundled with
// the site: uk-towns.json, GeoNames towns in the United Kingdom with 5,000+ people ([name, nation, lat, lon], rounded to
// 2 dp). It is loaded with a dynamic import() ONLY when the town picker opens, so it is its own file: never part of the
// Atlas's first load, never on any other page. Matching runs on the device; nothing typed is sent anywhere.
//
// Order of the options: places that have events first (the Atlas's own places, most events first), then bundled towns.
// A bundled town that is already one of those places (same name, within ~15 km) is not listed twice. Towns that share
// a name show their nation ("Newport, Wales").

import type { AtlasPlace } from '@/lib/atlas/data'

export interface UkTown {
  name: string
  /** England / Scotland / Wales / Northern Ireland ('' when GeoNames has none) */
  nation: string
  lat: number
  lon: number
  /** what the list shows: the name, or "Name, Nation" when another town has the same name */
  label: string
}

export interface TownOption {
  key: string
  label: string
  /** grey second part (the country of a place with events) */
  sub: string | null
  /** events at this place (places with events only) */
  count: number | null
  lat: number
  lon: number
}

const MAX_TOWNS = 5000
const norm = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

/** Reads the bundled list defensively: rows that are not [name, nation, lat, lon] inside the UK's box are skipped. */
export function parseUkTowns(raw: unknown): UkTown[] {
  const rows = raw && typeof raw === 'object' && Array.isArray((raw as { towns?: unknown }).towns) ? (raw as { towns: unknown[] }).towns : []
  const towns: Omit<UkTown, 'label'>[] = []
  for (const r of rows.slice(0, MAX_TOWNS)) {
    if (!Array.isArray(r) || r.length < 4) continue
    const [name, nation, lat, lon] = r
    if (typeof name !== 'string' || !name.trim() || typeof nation !== 'string') continue
    if (typeof lat !== 'number' || typeof lon !== 'number' || lat < 49 || lat > 61 || lon < -9 || lon > 2.5) continue
    towns.push({ name: name.trim().slice(0, 80), nation: nation.trim(), lat, lon })
  }
  const seen = new Map<string, number>()
  for (const t of towns) seen.set(norm(t.name), (seen.get(norm(t.name)) ?? 0) + 1)
  return towns.map((t) => ({ ...t, label: (seen.get(norm(t.name)) ?? 0) > 1 && t.nation ? `${t.name}, ${t.nation}` : t.name }))
}

let loading: Promise<UkTown[]> | null = null

/** The bundled list, fetched as its own chunk the first time the town picker opens (then kept in memory). */
export function loadUkTowns(): Promise<UkTown[]> {
  loading ??= import('./uk-towns.json').then(
    (m) => parseUkTowns((m as { default?: unknown }).default ?? m),
    (err: unknown) => {
      loading = null
      throw err
    }
  )
  return loading
}

const SAME_TOWN_DEG = 0.15

/**
 * The town picker's options for what is typed. Places with events: city starts with the words, then contains them,
 * most events first (as before). Then bundled towns the same way, alphabetical, skipping any that is already a place
 * with events. Nothing typed: the six places with the most events.
 */
export function townOptions(
  index: readonly { place: AtlasPlace; all: number }[],
  towns: readonly UkTown[],
  query: string,
  limit = 8
): TownOption[] {
  const fromPlace = (x: { place: AtlasPlace; all: number }): TownOption => ({
    key: `p:${x.place.key}`,
    label: x.place.city,
    sub: x.place.country,
    count: x.all,
    lat: x.place.lat as number,
    lon: x.place.lon as number,
  })
  const placed = index.filter((x) => x.place.lat !== null && x.place.lon !== null)
  const q = norm(query.trim())
  if (!q) return placed.slice(0, 6).map(fromPlace)

  const starts = placed.filter((x) => norm(x.place.city).startsWith(q))
  const contains = placed.filter((x) => !norm(x.place.city).startsWith(q) && norm(`${x.place.city} ${x.place.country ?? ''}`).includes(q))
  const out = [...starts, ...contains].slice(0, limit).map(fromPlace)
  if (out.length >= limit) return out

  const isPlace = (t: UkTown) =>
    placed.some((x) => norm(x.place.city) === norm(t.name) && Math.abs((x.place.lat as number) - t.lat) < SAME_TOWN_DEG && Math.abs((x.place.lon as number) - t.lon) < SAME_TOWN_DEG * 1.6)
  const fresh = towns.filter((t) => norm(t.label).includes(q) && !isPlace(t))
  const byName = (a: UkTown, b: UkTown) => a.label.localeCompare(b.label)
  const tStarts = fresh.filter((t) => norm(t.name).startsWith(q)).sort(byName)
  const tContains = fresh.filter((t) => !norm(t.name).startsWith(q)).sort(byName)
  for (const t of [...tStarts, ...tContains]) {
    if (out.length >= limit) break
    out.push({ key: `t:${t.label}|${t.lat},${t.lon}`, label: t.label, sub: null, count: null, lat: t.lat, lon: t.lon })
  }
  return out
}

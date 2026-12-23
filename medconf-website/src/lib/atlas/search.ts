// "Search a city or event" (pure): countries (fit the map), places (open the city), events (open the event's city),
// over the Atlas's own data only (no outside lookup). Places and events come from the CURRENT filtered map, so a
// result never leads to an empty city; a place with nothing under the filters is still listed with 0 so the visitor
// learns why.

import type { AtlasData, AtlasPlace } from '@/lib/atlas/data'
import type { Placements } from '@/lib/atlas/group'

export interface SearchResults {
  countries: string[]
  places: { place: AtlasPlace; total: number }[]
  events: { event: number; place: string }[]
}

const norm = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

/** Distinct placed places, one per (city, country), most events first. */
export function placeIndex(data: AtlasData): { place: AtlasPlace; all: number }[] {
  const byKey = new Map<string, { place: AtlasPlace; all: number }>()
  const add = (pi: number | null) => {
    if (pi === null) return
    const p = data.places[pi]
    if (!p || p.lat === null || p.lon === null) return
    const k = `${norm(p.city)}|${p.country ?? ''}`
    const cur = byKey.get(k)
    if (cur) cur.all++
    else byKey.set(k, { place: p, all: 1 })
  }
  for (const e of data.events) add(e.place)
  for (const s of data.sessions) add(s.place)
  return [...byKey.values()].sort((a, b) => b.all - a.all || a.place.city.localeCompare(b.place.city))
}

export function searchAtlas(data: AtlasData, index: ReturnType<typeof placeIndex>, p: Placements, query: string): SearchResults {
  const q = norm(query.trim())
  if (q.length < 2) return { countries: [], places: [], events: [] }

  const countries = [...new Set(index.map((x) => x.place.country).filter((c): c is string => !!c))]
    .filter((c) => norm(c).startsWith(q))
    .slice(0, 2)

  const places = index
    .filter((x) => norm(`${x.place.city} ${x.place.country ?? ''}`).includes(q))
    .sort((a, b) => Number(norm(b.place.city).startsWith(q)) - Number(norm(a.place.city).startsWith(q)) || b.all - a.all)
    .slice(0, 4)
    .map((x) => ({ place: x.place, total: p.cities.get(x.place.key)?.total ?? 0 }))

  const events: SearchResults['events'] = []
  const seen = new Set<number>()
  for (const g of p.cities.values()) {
    for (const ei of g.events) {
      if (seen.has(ei) || !norm(data.events[ei].name).includes(q)) continue
      seen.add(ei)
      events.push({ event: ei, place: g.key })
    }
  }
  events.sort((a, b) => (data.events[a.event].start ?? '9').localeCompare(data.events[b.event].start ?? '9'))

  return { countries, places, events: events.slice(0, 5) }
}

// src/lib/home/globe.ts
//
// Places for the hero's route globe. The homepage data (home_preview) carries no city for any event, so the globe
// cannot plot real ones without a new query (out of scope). It shows a fixed, representative set of congress
// cities and SAYS so: the caption and canvas label call them example routes (Level-2 decision, K-HOME).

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

/**
 * Pick the globe's places. Real city names (when a caller has them) are matched against the known coordinates;
 * at least `min` matches are needed, otherwise the representative list is used and marked as an example.
 */
export function selectGlobePlaces(realCities: ReadonlyArray<string | null | undefined> = [], min = 4): GlobeSelection {
  const known = new Map(EXAMPLE_PLACES.map((p) => [p.name.toLowerCase(), p]))
  const seen = new Set<string>()
  const matched: GlobePlace[] = []
  for (const city of realCities) {
    const key = (city ?? '').trim().toLowerCase()
    const place = known.get(key)
    if (place && !seen.has(key) && key !== GLOBE_HUB.name.toLowerCase()) {
      seen.add(key)
      matched.push(place)
    }
  }
  if (matched.length >= min) return { places: matched, example: false }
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
  return `${sel.example ? 'Example routes' : 'Routes'} from London to ${listOf(sel.places.map((p) => p.name))}.`
}

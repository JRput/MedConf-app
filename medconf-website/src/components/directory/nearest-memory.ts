// The directory's Nearest sort keeps the chosen place in this module's memory and nowhere else (ATLAS-P2-T2): no URL,
// no storage, no cookie, no request, no analytics. Like lib/atlas/return.ts it survives in-app navigation in the same
// tab (open an event, come Back, the list is still sorted), and is gone on reload or in a new tab. Choosing another
// sort forgets it.

import type { NearestPlace } from '@/lib/atlas/nearest'
import type { Units } from '@/lib/atlas/distance'

let place: NearestPlace | null = null
let units: Units = 'mi'

export function rememberedPlace(): NearestPlace | null {
  return place
}

export function rememberPlace(next: NearestPlace | null): void {
  place = next ? { lat: next.lat, lon: next.lon, label: next.label } : null
}

export function forgetPlace(): void {
  place = null
}

export function rememberedUnits(): Units {
  return units
}

export function rememberUnits(next: Units): void {
  units = next === 'km' ? 'km' : 'mi'
}

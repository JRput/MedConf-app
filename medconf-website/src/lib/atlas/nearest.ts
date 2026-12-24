// The directory's "Nearest" sort (pure; ATLAS-P2-T2). Runs on the visitor's device only, over the Atlas's own data
// (/api/atlas, decoded by lib/atlas/data.ts) and the Atlas's own filter code (lib/atlas/filters.ts selectAtlas, which
// takes the directory's filter shape), so the Nearest list, the Atlas pins and the Atlas totals always agree.
//
//   distance   to the nearest pin of the event: its city, or for a course the nearest upcoming session town that passes
//              the filters (selectAtlas already places courses at their session towns); measured to city centres, so
//              every reading is "about" (lib/atlas/distance.ts distanceWords, the Atlas's own words and units)
//   order      nearest first; equal distances by date (a course: its first session at that town), then by name
//   left out   online events and events without a place yet: counted, never sorted (they have no distance)
//
// Privacy: the place is a function argument only. Nothing here stores it, sends it, or writes it to a URL; the caller
// keeps it in memory (components/directory/nearest-memory.ts).

import type { DirectoryFilters } from '@/lib/directory-query'
import type { DirectoryEvent } from '@/lib/directory'
import type { AtlasData, AtlasEvent } from '@/lib/atlas/data'
import { selectAtlas } from '@/lib/atlas/filters'
import { distanceWords, haversineMi, type Units } from '@/lib/atlas/distance'
import type { NearPoint } from '@/lib/atlas/group'
import { cardDates, toDirectoryEvent } from '@/lib/atlas/cards'

/** A chosen place: the device's (coarse) position or a town from the Atlas's own place list. */
export interface NearestPlace extends NearPoint {
  /** "Your location" or the town's name; shown on the page only */
  label: string
}

export interface NearestItem {
  /** event index in data.events */
  event: number
  /** great-circle miles to the nearest pin */
  miles: number
  /** place index (data.places) of that pin */
  place: number
  /** the pin is one of the course's session towns */
  viaSession: boolean
  /** the date used to break a tie: the session's start at that town for a course, else the event's start */
  date: string | null
}

export interface NearestResult {
  /** nearest first */
  items: NearestItem[]
  /** online events matching the filters (not in Nearest) */
  online: number
  /** events matching the filters with no place yet (not in Nearest) */
  unplaced: number
}

/** Distances closer than this are the same place (city centres are shared to the metre). */
const SAME_MILES = 1e-6

/** Nearest first; ties by date (undated last), then by name, then by id (a total order). */
export function compareNearest(a: NearestItem, b: NearestItem, data: AtlasData): number {
  if (Math.abs(a.miles - b.miles) > SAME_MILES) return a.miles - b.miles
  if (a.date !== b.date) {
    if (!a.date) return 1
    if (!b.date) return -1
    return a.date < b.date ? -1 : 1
  }
  const ea = data.events[a.event], eb = data.events[b.event]
  const byName = ea.name.localeCompare(eb.name, 'en-GB', { sensitivity: 'base' })
  return byName || ea.id - eb.id
}

/**
 * Every event matching the directory filters, nearest to `near` first. `today` is the visitor's own calendar day
 * (date presets). The Atlas's month and the directory's region filter do not exist here: the Atlas data has no region,
 * so a region filter is not applied (the caller says so on the page).
 */
export function nearestEvents(data: AtlasData, filters: DirectoryFilters, near: NearPoint, today: string): NearestResult {
  const sel = selectAtlas(data, { filters: { ...filters, region: [] }, month: null }, today)
  const items: NearestItem[] = []
  for (const p of sel.placed) {
    const e = data.events[p.event]
    let best = -1
    let miles = Infinity
    for (const pi of p.places) {
      const pl = data.places[pi]
      if (!pl || pl.lat === null || pl.lon === null) continue
      const d = haversineMi(near.lat, near.lon, pl.lat, pl.lon)
      if (d < miles - SAME_MILES) {
        miles = d
        best = pi
      }
    }
    if (best < 0) continue
    const here = sessionStartAt(data, e, best)
    items.push({ event: p.event, miles, place: best, viaSession: here !== undefined, date: here ?? e.start })
  }
  items.sort((a, b) => compareNearest(a, b, data))
  return { items, online: sel.online.length, unplaced: sel.unplaced.length }
}

/** The first upcoming session of `e` at place `pi` (undefined when the pin is not a session town). */
function sessionStartAt(data: AtlasData, e: AtlasEvent, pi: number): string | undefined {
  let first: string | undefined
  for (const si of e.sessions) {
    const s = data.sessions[si]
    if (s && s.place === pi && (first === undefined || s.start < first)) first = s.start
  }
  return first
}

/** A page number that exists for `total` items (1 when there are none). */
export function clampPage(page: number, total: number, pageSize: number): number {
  const size = pageSize > 0 ? pageSize : 1
  const last = Math.max(1, Math.ceil(total / size))
  return Math.min(Math.max(1, Math.floor(page) || 1), last)
}

/** One page of the sorted list, client-side, with the directory's page size. */
export function nearestPage<T>(items: readonly T[], page: number, pageSize: number): { rows: T[]; page: number } {
  const p = clampPage(page, items.length, pageSize)
  const start = (p - 1) * pageSize
  return { rows: items.slice(start, start + pageSize), page: p }
}

/** "About 40 miles away", "Under 5 km away"; a course adds its session town ("… · nearest session in Leeds"). */
export function nearestDistanceLine(item: NearestItem, data: AtlasData, units: Units): string {
  const words = distanceWords(item.miles, units)
  const line = `${words.charAt(0).toUpperCase()}${words.slice(1)} away`
  if (!item.viaSession) return line
  const town = data.places[item.place]?.city
  return town ? `${line} · nearest session in ${town}` : line
}

const fmt = (n: number) => n.toLocaleString('en-GB')

/** The one line about what Nearest leaves out, with counts; null when nothing is left out. */
export function notInNearestLine(online: number, unplaced: number): string | null {
  const parts: string[] = []
  if (online > 0) parts.push(`${fmt(online)} online ${online === 1 ? 'event' : 'events'}`)
  if (unplaced > 0) parts.push(`${fmt(unplaced)} ${unplaced === 1 ? 'event' : 'events'} without a place yet`)
  if (!parts.length) return null
  return `Not sorted by distance: ${parts.join(' and ')}.`
}

/**
 * The directory row for an Atlas event (the site's row component reads a DirectoryEvent); links to the plain event page.
 * A course placed by its nearest session town shows THAT session's dates (the Atlas's own cardDates), so a row reading
 * "nearest session in Leeds" never carries a London date (F-ATLAS-P2 #4).
 *
 * Facts the Atlas payload does not carry are left out, never defaulted (F-ATLAS-P2 #8, Level-2 decision):
 *   - the abstract note TEXT is not in the payload: the undated "Abstracts open" badge and the summary's note line do
 *     not show (dated readings are the same as the Date list's: they never use the note);
 *   - only the LOWEST price travels (no highest price, no tier count): a lowest price of 0 could be a member-only free
 *     ticket beside paid ones, so it is dropped rather than shown as "Free";
 *   - KNOWN GAP: the sold-out flag is not in atlas_data() / the /api/atlas payload at all, so a sold-out event cannot
 *     show "Sold out" here (needs is_sold_out in atlas_data() and a FLAG bit in lib/atlas/data.ts: a database change).
 *     A row with a price above 0 reads "£X" where the Date list may read "from £X" (price_max / tier count missing).
 */
export function nearestRow(item: NearestItem, data: AtlasData): DirectoryEvent {
  const e = data.events[item.event]
  const base = toDirectoryEvent(e, data)
  const row: DirectoryEvent = { ...base, href: `/conferences/${e.id}`, priceMin: base.priceMin === 0 ? null : base.priceMin }
  if (!item.viaSession) return row
  const d = cardDates(e, data, data.places[item.place]?.key ?? null)
  return d.sessionHere ? { ...row, startDate: d.start, endDate: d.end } : row
}

/* ------------------------------------------------------------------ directory page state (F-ATLAS-P2 #5, #7) */

/** A place was chosen or changed: the page to go to (1) when the list is not on its first page, else null (stay). */
export function pageAfterPlace(next: NearestPlace | null, page: number): 1 | null {
  return next !== null && page !== 1 ? 1 : null
}

/** The directory header's count: while Nearest lists events, the events it lists; otherwise the server's total. */
export function directoryHeaderTotal(nearestOn: boolean, nearestTotal: number | null, serverTotal: number): number {
  return nearestOn && nearestTotal !== null ? nearestTotal : serverTotal
}

/* ------------------------------------------------------------------ location permission on the directory */

/** The directory list itself: the one directory address served with geolocation=(self) (next.config.ts). */
export function isDirectoryListPath(pathname: string): boolean {
  return /^\/conferences\/?$/.test(pathname)
}

/**
 * The Atlas's per-document rule (lib/atlas/policy.ts shouldReloadForLocation) for the directory: a Permissions-Policy
 * belongs to the DOCUMENT, so a visitor who reached /conferences by an in-app link is still under the first page's
 * geolocation=(). Reload once, only when the browser says location is blocked AND this document was not loaded at
 * /conferences; the reloaded document was, so it can never happen twice (no stored marker).
 *
 * @param allows lib/atlas/policy.ts policyAllowsLocation() (null = the browser cannot say: never reload)
 * @param loadedUrl lib/atlas/policy.ts loadedDocumentUrl()
 */
export function shouldReloadForNearest(allows: boolean | null, loadedUrl: string | null | undefined): boolean {
  if (allows !== false || !loadedUrl) return false
  try {
    return !isDirectoryListPath(new URL(loadedUrl).pathname)
  } catch {
    return false
  }
}

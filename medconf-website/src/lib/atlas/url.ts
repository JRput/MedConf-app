// The Atlas URL (pure): a copied link restores the same view (ATLAS-B2 §7). Written with history.replaceState, so
// moving the map never adds history entries.
//
// Parameters (Level-2 decision, recorded in the B2 report):
//   the directory's own filter parameters (lib/directory-url.ts: q, specialty, countries, scope, format, type, price,
//   society, cpd, abstractsOpen, earlybird, nonclinical, datePreset/dateFrom/dateTo), so /conferences and /atlas read
//   one link the same way; sort/page/pageSize are list-only and never written here; region is not carried by the
//   Atlas and is dropped
//   month   YYYY-MM (the month timeline)
//   city    "<City>~<Country>" (or "<City>" for a place without a country): the open popup / panel
//   event   an event id inside that city (flashed and scrolled into view)
//   at      "<lng>,<lat>,<zoom>" rounded to what the zoom can show
//
// The Near me point is NOT a parameter, on purpose: a location never leaves the page (privacy; plan §4).

import { DEFAULT_FILTERS, defaultSortFor, type DirectoryFilters } from '@/lib/directory-query'
import { parseDirectoryUrl, serializeDirectoryFilters } from '@/lib/directory-url'

export interface AtlasCamera {
  lng: number
  lat: number
  zoom: number
}

export interface AtlasCityRef {
  city: string
  country: string | null
}

export interface AtlasUrlState {
  filters: DirectoryFilters
  month: string | null
  city: AtlasCityRef | null
  event: number | null
  camera: AtlasCamera | null
}

/** Parameters the Atlas owns, on top of the directory's. */
export const ATLAS_PARAMS = ['month', 'city', 'event', 'at'] as const

const MAX_TEXT = 120

export function parseAtlasUrl(params: URLSearchParams | string): AtlasUrlState {
  const p = typeof params === 'string' ? new URLSearchParams(params) : params
  const filters: DirectoryFilters = {
    ...parseDirectoryUrl(p),
    region: [],
    sort: DEFAULT_FILTERS.sort,
    page: DEFAULT_FILTERS.page,
    pageSize: DEFAULT_FILTERS.pageSize,
  }
  filters.sort = defaultSortFor(filters.q)

  const monthRaw = p.get('month')
  const month = monthRaw && /^\d{4}-(0[1-9]|1[0-2])$/.test(monthRaw) ? monthRaw : null

  const cityRaw = p.get('city')?.trim().slice(0, MAX_TEXT * 2) ?? ''
  let city: AtlasCityRef | null = null
  if (cityRaw) {
    const i = cityRaw.lastIndexOf('~')
    const name = (i < 0 ? cityRaw : cityRaw.slice(0, i)).trim().slice(0, MAX_TEXT)
    const country = i < 0 ? null : cityRaw.slice(i + 1).trim().slice(0, MAX_TEXT) || null
    if (name) city = { city: name, country }
  }

  const eventRaw = p.get('event')
  const event = eventRaw && /^\d{1,12}$/.test(eventRaw) && Number(eventRaw) > 0 ? Number(eventRaw) : null

  return { filters, month, city, event: city ? event : null, camera: parseCamera(p.get('at')) }
}

export function parseCamera(raw: string | null): AtlasCamera | null {
  if (!raw) return null
  const parts = raw.split(',').map((s) => Number(s.trim()))
  if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) return null
  const [lng, lat, zoom] = parts
  if (Math.abs(lat) > 85 || Math.abs(lng) > 540 || zoom < 0 || zoom > 22) return null
  const r6 = (n: number) => Math.round(n * 1e6) / 1e6
  return { lng: r6(wrapLng(lng)), lat: r6(lat), zoom: r6(zoom) }
}

function wrapLng(lng: number): number {
  const w = ((((lng + 180) % 360) + 360) % 360) - 180
  return w === -180 ? 180 : w
}

/** Rounded camera: about a pixel's worth of precision at that zoom, so links stay short and stable. */
export function formatCamera(c: AtlasCamera): string {
  const dp = c.zoom < 4 ? 1 : c.zoom < 8 ? 2 : 3
  const r = (n: number, d: number) => {
    const s = n.toFixed(d)
    return s.includes('.') ? s.replace(/0+$/, '').replace(/\.$/, '') : s
  }
  const lng = r(wrapLng(c.lng), dp)
  return `${lng === '-0' ? '0' : lng},${r(c.lat, dp) === '-0' ? '0' : r(c.lat, dp)},${r(c.zoom, 2)}`
}

export function cityParam(ref: AtlasCityRef): string {
  return ref.country ? `${ref.city}~${ref.country}` : ref.city
}

/** The full query string for the Atlas (no leading "?"). Anything at its default is left out. */
export function serializeAtlasUrl(s: AtlasUrlState): URLSearchParams {
  const p = serializeDirectoryFilters({
    ...s.filters,
    region: [],
    sort: defaultSortFor(s.filters.q),
    page: DEFAULT_FILTERS.page,
    pageSize: DEFAULT_FILTERS.pageSize,
  })
  if (s.month) p.set('month', s.month)
  if (s.city) {
    p.set('city', cityParam(s.city))
    if (s.event) p.set('event', String(s.event))
  }
  if (s.camera) p.set('at', formatCamera(s.camera))
  return p
}

/** The directory list with the same filters (for "← Directory", the online link and "without a place yet"). */
export function directoryHref(filters: DirectoryFilters, patch: Partial<DirectoryFilters> = {}): string {
  const f = { ...filters, ...patch, region: [], page: 1, pageSize: DEFAULT_FILTERS.pageSize }
  f.sort = defaultSortFor(f.q)
  const qs = serializeDirectoryFilters(f).toString()
  return qs ? `/conferences?${qs}` : '/conferences'
}

/**
 * What the page writes: the view, plus the camera unless Near me is on. While Near me is on the map is centred on the
 * visitor's own position, so the camera itself would give the location away: it is left out until Near me closes.
 */
export function urlForWrite(view: AtlasUrlState, camera: AtlasCamera | null, nearActive: boolean): AtlasUrlState {
  return { ...view, camera: nearActive ? null : camera }
}

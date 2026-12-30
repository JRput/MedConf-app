// src/lib/directory-url.ts
// Serialise/parse DirectoryFilters ⇄ URLSearchParams so directory links stay
// shareable/bookmarkable — the same pattern useConferences.ts already uses
// (readFiltersFromUrl/writeFiltersToUrl), extended for the new filter
// fields. Existing param names (`q`, `specialty`, `maxPrice`, `source`,
// `society`, `sort`, `type`, `scope`, `region`) are kept so old links don't
// break; `maxPrice`/`source`/`scope` are the ones NOT part of
// DirectoryFilters (they belonged to the old client-side-filter model) and
// are intentionally dropped here rather than carried forward — see the W2a
// report for how the UI agent should handle them if old links need to
// resolve to something.

import type { ScopeFilter, DatePreset, DirectoryFilters, DirectoryFormat, DirectorySort, DirectoryType, PriceFilter } from './directory-query'
import { DEFAULT_FILTERS, defaultSortFor } from './directory-query'

const FORMATS: DirectoryFormat[] = ['in_person', 'online', 'hybrid']
const TYPES: DirectoryType[] = ['conference', 'course', 'workshop', 'degree']
const PRESETS: DatePreset[] = ['this-month', 'next-3-months', 'this-year']
const PRICES: PriceFilter[] = ['free', 'under-100', '100-300', '300-500', 'over-500', 'any']
// 'nearest' is a device-only sort (ATLAS-P2-T2): kept in the URL for the list, mapped to 'date' by every server reader.
const SORTS: DirectorySort[] = ['date', 'newest', 'price', 'relevance', 'deadline', 'nearest']
const SCOPES: ScopeFilter[] = ['uk', 'international', 'online']

function isOneOf<T extends string>(value: string, allowed: readonly T[]): value is T {
  return (allowed as readonly string[]).includes(value)
}

/** Public-endpoint bounds: stops huge range() windows and unbounded cache-key space. */
export const MAX_PAGE_SIZE = 100
export const MAX_PAGE = 1000

/** Dates are interpolated into a PostgREST filter string, so accept only YYYY-MM-DD. */
function isoDateOrNull(v: string | null): string | null {
  return v !== null && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : null
}

function csv(params: URLSearchParams, key: string): string[] {
  const v = params.get(key)
  if (!v) return []
  return v.split(',').map((s) => s.trim()).filter(Boolean)
}

/** Parse a URLSearchParams (or query string) into a full DirectoryFilters, filling in defaults. */
export function parseDirectoryUrl(params: URLSearchParams | string): DirectoryFilters {
  const p = typeof params === 'string' ? new URLSearchParams(params) : params

  const datePresetRaw = p.get('datePreset')
  const datePreset = datePresetRaw && isOneOf(datePresetRaw, PRESETS) ? datePresetRaw : null

  const priceRaw = p.get('price')
  // Back-compat for pre-W2 links: `maxPrice=<GBP>` from the old client-side-
  // filter model. Only consulted when the new `price` param is absent, so a
  // fresh link always wins. `source`/`scope` (the other two retired params)
  // have no equivalent in the new model — the old UI's chip-per-source-row
  // and conference-scope split no longer exist — so they're intentionally
  // dropped rather than mapped.
  const maxPriceRaw = Number(p.get('maxPrice'))
  // Legacy `price=under-300` (pre-2026-12 four-bucket model) maps to the £100–£300 band.
  const price =
    priceRaw === 'under-300'
      ? '100-300'
      : priceRaw && isOneOf(priceRaw, PRICES)
        ? priceRaw
        : Number.isFinite(maxPriceRaw) && maxPriceRaw > 0
          ? maxPriceRaw <= 100
            ? 'under-100'
            : maxPriceRaw <= 300
              ? '100-300'
              : 'any'
          : DEFAULT_FILTERS.price

  const q = p.get('q') ?? DEFAULT_FILTERS.q
  // Sort: an explicit value wins, except Relevance with no search term (nothing to rank by).
  // With no `sort` param the default depends on `q` (Relevance when searching, else Date).
  const sortRaw = p.get('sort')
  const sort: DirectorySort =
    sortRaw && isOneOf(sortRaw, SORTS) ? (sortRaw === 'relevance' && !q.trim() ? 'date' : sortRaw) : defaultSortFor(q)

  // `scope` replaces the legacy `country=uk|international` param (old links keep working).
  const scopeRaw = p.get('scope') ?? p.get('country')
  const scope = scopeRaw && isOneOf(scopeRaw, SCOPES) ? scopeRaw : null

  const pageRaw = Number(p.get('page'))
  const pageSizeRaw = Number(p.get('pageSize'))

  return {
    q,
    // Explicit from/to are ignored when a preset is set — resolveDatePreset()
    // in directory-query.ts takes precedence.
    dateFrom: datePreset ? null : isoDateOrNull(p.get('dateFrom')),
    dateTo: datePreset ? null : isoDateOrNull(p.get('dateTo')),
    datePreset,
    format: csv(p, 'format').filter((v): v is DirectoryFormat => isOneOf(v, FORMATS)),
    type: csv(p, 'type').filter((v): v is DirectoryType => isOneOf(v, TYPES)),
    specialty: csv(p, 'specialty'),
    region: csv(p, 'region'),
    scope,
    countryName: csv(p, 'countries'),
    nonClinical: p.get('nonclinical') === '1',
    price,
    society: csv(p, 'society'),
    cpd: p.get('cpd') === '1',
    abstractsOpen: p.get('abstractsOpen') === '1',
    abstractsOpening: p.get('abstractsOpening') === '1',
    earlyBirdSoon: p.get('earlybird') === '1',
    sort,
    page: Number.isFinite(pageRaw) && pageRaw > 0 ? Math.min(pageRaw, MAX_PAGE) : DEFAULT_FILTERS.page,
    pageSize:
      Number.isFinite(pageSizeRaw) && pageSizeRaw > 0
        ? Math.min(Math.max(1, pageSizeRaw), MAX_PAGE_SIZE)
        : DEFAULT_FILTERS.pageSize,
  }
}

/** Serialise a DirectoryFilters back to URLSearchParams, omitting anything at its default. */
export function serializeDirectoryFilters(f: DirectoryFilters): URLSearchParams {
  const p = new URLSearchParams()
  if (f.q) p.set('q', f.q)
  if (f.datePreset) p.set('datePreset', f.datePreset)
  else {
    if (f.dateFrom) p.set('dateFrom', f.dateFrom)
    if (f.dateTo) p.set('dateTo', f.dateTo)
  }
  if (f.format.length) p.set('format', f.format.join(','))
  if (f.type.length) p.set('type', f.type.join(','))
  if (f.specialty.length) p.set('specialty', f.specialty.join(','))
  if (f.region.length) p.set('region', f.region.join(','))
  if (f.scope) p.set('scope', f.scope)
  if (f.countryName.length) p.set('countries', f.countryName.join(','))
  if (f.nonClinical) p.set('nonclinical', '1')
  if (f.price !== DEFAULT_FILTERS.price) p.set('price', f.price)
  if (f.society.length) p.set('society', f.society.join(','))
  if (f.cpd) p.set('cpd', '1')
  if (f.abstractsOpen) p.set('abstractsOpen', '1')
  if (f.abstractsOpening) p.set('abstractsOpening', '1')
  if (f.earlyBirdSoon) p.set('earlybird', '1')
  // The default sort depends on whether a search term is present, so it is omitted only when it matches.
  if (f.sort !== defaultSortFor(f.q)) p.set('sort', f.sort)
  if (f.page !== DEFAULT_FILTERS.page) p.set('page', String(f.page))
  if (f.pageSize !== DEFAULT_FILTERS.pageSize) p.set('pageSize', String(f.pageSize))
  return p
}

/**
 * `?open=<id>`: the directory row expanded in place (kinetic D2). It is NOT a filter: parseDirectoryUrl and
 * serializeDirectoryFilters ignore it, so every filter, sort or page change (which rebuilds the query string from
 * DirectoryFilters) drops it, while refresh and Back keep it. Only positive whole ids are accepted.
 */
export const OPEN_PARAM = 'open'

export function parseOpenParam(params: URLSearchParams | string): number | null {
  const p = typeof params === 'string' ? new URLSearchParams(params) : params
  const raw = p.get(OPEN_PARAM)
  if (!raw || !/^\d{1,15}$/.test(raw)) return null
  const n = Number(raw)
  return Number.isSafeInteger(n) && n > 0 ? n : null
}

/** A copy of `params` with `open` set to `id`, or removed when `id` is null. Every other parameter is kept as is. */
export function withOpenParam(params: URLSearchParams | string, id: number | null): URLSearchParams {
  const p = new URLSearchParams(params)
  p.delete(OPEN_PARAM)
  if (id !== null && Number.isSafeInteger(id) && id > 0) p.set(OPEN_PARAM, String(id))
  return p
}

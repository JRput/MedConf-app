// src/lib/directory-query.ts
//
// Server-callable query layer for the directory. Replaces the
// "download everything, filter in JS" pattern in useConferences.ts (see
// ../../../reports/website-audit/code.md §2 items 1-2) with DB-side
// filtering/sorting/pagination against the `directory_events` view and
// `directory_facets()` RPC added by
// supabase/migrations/20261002000000_directory_query_layer.sql.
//
// Pure functions over a SupabaseClient — callable from a server component,
// a route handler (see src/app/api/directory/route.ts), or the browser
// client, since none of this depends on cookies/headers.
//
// Text search: uses Postgres `textSearch` against the generated
// `search_vector` tsvector column (name + description + specialty + city —
// see the migration) with `type: 'websearch'` so users can type natural
// phrases ("asco 2026 oncology"). Falls back to `.or(ilike...)` on
// name/specialty/city ONLY if `search_vector` is reported missing (e.g. the
// migration hasn't been applied yet to the project this code is pointed
// at) — see `queryDirectory`'s catch block. Once the migration is
// confirmed applied in all environments this fallback can be deleted.

import type { SupabaseClient } from '@supabase/supabase-js'
import { directoryEventForFilters, type DirectoryEvent, type DirectoryEventRow } from './directory'
import { canonicalSpecialty, rawValuesForParent } from './taxonomy/specialties'
import { earlyBirdSoonWindow } from './reminders/labels'

export type DirectoryFormat = 'in_person' | 'online' | 'hybrid'
export type DirectoryType = 'conference' | 'course' | 'workshop' | 'degree'
export type DatePreset = 'this-month' | 'next-3-months' | 'this-year'
/** GBP price bands (UX Brief A section 5); see ./price-bands.ts. 'any' = no price filter. */
export type PriceFilter = 'free' | 'under-100' | '100-300' | '300-500' | 'over-500' | 'any'
export type DirectorySort = 'date' | 'newest' | 'price' | 'relevance' | 'deadline'
/** Place scope (UX Brief A section 4.6), matches directory_events.place_scope. */
export type ScopeFilter = 'uk' | 'international' | 'online'

/**
 * Sort used when the URL does not say otherwise: Relevance while a search term is present,
 * otherwise Date. Relevance without a search term has nothing to rank by, so it never sticks.
 */
export function defaultSortFor(q: string): DirectorySort {
  return q.trim() ? 'relevance' : 'date'
}

/**
 * The sort to carry when the search term changes. A sort that was just the default for the old
 * term follows the default for the new one (typing a term switches to Relevance, clearing it goes
 * back to Date); an explicit choice (Price, Newest, Deadline, or Date while searching) is kept,
 * except Relevance with no term, which cannot rank anything.
 */
export function sortAfterQueryChange(prev: { q: string; sort: DirectorySort }, nextQ: string): DirectorySort {
  if (prev.sort === defaultSortFor(prev.q)) return defaultSortFor(nextQ)
  if (prev.sort === 'relevance' && !nextQ.trim()) return 'date'
  return prev.sort
}

/** Number of directory filters switched on, for the "Filters (n)" badge. Search text and sort are not counted. */
export function countActiveFilters(f: DirectoryFilters): number {
  let n = 0
  if (f.datePreset || f.dateFrom || f.dateTo) n++
  if (f.format.length) n++
  if (f.type.length) n++
  if (f.specialty.length) n++
  if (f.scope || f.region.length || f.countryName.length) n++
  if (f.price !== 'any') n++
  if (f.society.length) n++
  if (f.cpd) n++
  if (f.abstractsOpen) n++
  if (f.earlyBirdSoon) n++
  if (f.nonClinical) n++
  return n
}

export interface DirectoryFilters {
  q: string
  dateFrom: string | null // ISO YYYY-MM-DD
  dateTo: string | null
  datePreset: DatePreset | null
  format: DirectoryFormat[]
  type: DirectoryType[]
  /** Canonical PARENT slugs (src/lib/taxonomy/specialties.ts), not raw DB values. */
  specialty: string[]
  /** Canonical UK regions (src/lib/taxonomy/regions.ts). */
  region: string[]
  /** All / UK / International / Online. null = All. */
  scope: ScopeFilter | null
  /** Canonical country names (directory_events.country), international events only in the UI. */
  countryName: string[]
  /** false (default) hides non-clinical events (UX Brief A section 2); true shows them too. */
  nonClinical: boolean
  /** "no pricing row" is a distinct, unknown state — NEVER coerced to free. */
  price: PriceFilter
  /** scraper_sources.society short codes (see taxonomy/societies.ts), not source_id. */
  society: string[]
  cpd: boolean
  abstractsOpen: boolean
  /** Earliest future early-bird price ends within the next 14 days (view column next_early_bird_deadline). */
  earlyBirdSoon: boolean
  sort: DirectorySort
  page: number
  pageSize: number
}

export const DEFAULT_FILTERS: DirectoryFilters = {
  q: '',
  dateFrom: null,
  dateTo: null,
  datePreset: null,
  format: [],
  type: [],
  specialty: [],
  region: [],
  scope: null,
  countryName: [],
  nonClinical: false,
  price: 'any',
  society: [],
  cpd: false,
  abstractsOpen: false,
  earlyBirdSoon: false,
  sort: 'date',
  page: 1,
  pageSize: 30,
}

/** Resolve a datePreset into a concrete [from, to] ISO range, "today" anchored. */
export function resolveDatePreset(preset: DatePreset, today = new Date()): { from: string; to: string } {
  const y = today.getFullYear()
  const m = today.getMonth()
  const d = today.getDate()
  const iso = (dt: Date) => dt.toISOString().slice(0, 10)
  switch (preset) {
    case 'this-month':
      return { from: iso(new Date(y, m, d)), to: iso(new Date(y, m + 1, 0)) }
    case 'next-3-months':
      return { from: iso(new Date(y, m, d)), to: iso(new Date(y, m + 3, 0)) }
    case 'this-year':
      return { from: iso(new Date(y, m, d)), to: iso(new Date(y, 11, 31)) }
  }
}

function effectiveDateRange(f: DirectoryFilters): { from: string | null; to: string | null } {
  if (f.datePreset) return resolveDatePreset(f.datePreset)
  return { from: f.dateFrom, to: f.dateTo }
}

/**
 * The DB column stores raw free-text specialty values; the taxonomy only
 * exists in TypeScript (specialties.ts). So filtering by a chosen parent
 * slug means expanding it to every raw value that maps to it BEFORE the
 * query goes out — the DB never sees "oncology", only
 * ["Oncology","Clinical Oncology","Surgical Oncology", ...].
 */
export function expandSpecialtyFilter(parentSlugs: string[]): string[] {
  return parentSlugs.flatMap((slug) => rawValuesForParent(slug))
}

export interface DirectoryPage {
  rows: DirectoryEvent[]
  total: number
  page: number
  pageSize: number
}

/**
 * Apply every DirectoryFilters field except pagination/sort to a
 * `directory_events` query builder. Shared between queryDirectory (which
 * also paginates/sorts) and the facet RPC's parameter list (which needs
 * the same expanded specialty + date-range values).
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function applyFilters(query: any, f: DirectoryFilters, rawSpecialty: string[], useIlikeSearch = false): any {
  let q = query

  if (f.format.length) q = q.in('event_format', f.format)
  if (f.type.length) q = q.in('event_type', f.type)
  if (rawSpecialty.length) q = q.in('specialty', rawSpecialty)
  if (f.region.length) q = q.or(regionOrFilter(f.region))
  if (f.scope) q = q.eq('place_scope', f.scope)
  if (f.countryName.length) q = q.in('country', f.countryName)
  if (!f.nonClinical) q = q.eq('is_non_clinical', false)
  if (f.society.length) q = q.in('society', f.society)
  if (f.cpd) q = q.eq('cpd_accredited', true)
  if (f.abstractsOpen) q = q.eq('abstract_open', true)
  if (f.earlyBirdSoon) {
    // Mirrors directory_facets: next_early_bird_deadline between today and today + 14 days, inclusive.
    const w = earlyBirdSoonWindow()
    q = q.gte('next_early_bird_deadline', w.from).lte('next_early_bird_deadline', w.to)
  }

  const { from, to } = effectiveDateRange(f)
  // Overlap semantics, not "starts inside the window": an event that started
  // before `from` but is still running through it (end_date >= from) must
  // stay — otherwise a long-running course/on-demand window vanishes from
  // "This month" the moment it's already begun. A null end_date is a
  // single/unknown-length event, so its own start_date stands in for its end.
  if (to) q = q.lte('start_date', to)
  if (from) q = q.or(`end_date.gte.${from},and(end_date.is.null,start_date.gte.${from})`)

  // Price band on the GBP-equivalent of the cheapest tier (view column price_band). 'unknown'
  // (no priced tier, or a currency with no rate) never matches a band; 'any' applies no filter.
  if (f.price !== 'any') q = q.eq('price_band', f.price)

  if (f.q.trim()) {
    q = useIlikeSearch
      ? q.or(ilikeOrFilter(f.q))
      : q.textSearch('search_vector', f.q.trim(), { type: 'websearch', config: 'english' })
  }

  return q
}

/** Quote one value for a PostgREST list/array literal: wrap in double quotes, escape backslash and quote. */
function pgQuote(v: string): string {
  return `"${v.replace(/\\/g, '\\\\').replace(/"/g, '\\"')}"`
}

/**
 * Region filter: the course's own region IN (...) OR any of its session/centre regions overlaps the
 * selection (`location_regions` array overlap). Mirrors `region = ANY(p_region) OR location_regions && p_region`
 * in directory_facets / directory_relevance_ids, so counts and rows agree.
 */
export function regionOrFilter(regions: readonly string[]): string {
  const q = regions.map(pgQuote)
  return `region.in.(${q.join(',')}),location_regions.ov.{${q.join(',')}}`
}

/** Strip characters that are structural in a PostgREST `.or()` filter string. */
export function sanitizeIlikeTerm(term: string): string {
  return term.replace(/[,()"\\]/g, ' ').trim()
}

export function ilikeOrFilter(raw: string): string {
  const t = sanitizeIlikeTerm(raw)
  return `conference_name.ilike.%${t}%,specialty.ilike.%${t}%,city.ilike.%${t}%`
}

export interface DatePageSplit {
  upcoming: { start: number; end: number } | null
  ongoing: { start: number; end: number } | null
}

/**
 * The default 'date' sort puts events that haven't started yet first
 * (ascending by start_date), then events that HAVE started but haven't
 * ended yet — "ongoing" — ordered by end_date. Before this, a long-running
 * course window (e.g. "1 Jul 2026 – 30 Jun 2027") sorted by its start_date
 * like anything else, so it could out-rank events starting next week and
 * make the directory's first page look stale (see the W2 owner's fix
 * request). Postgres can express the ordering in one query as
 * `ORDER BY (start_date < current_date), start_date` — the general-purpose
 * Postgres client used here can't send that expression as an `.order()`
 * call (it takes a column name, not an expression), so queryDirectory runs
 * the two groups as separate counted/ranged queries and concatenates them.
 *
 * This function is the pure arithmetic for where a given page/pageSize
 * window falls across that 2-group split, kept separate so it's
 * unit-testable without a database — see __tests__/directory-query.test.ts.
 */
export function splitDatePage(countUpcoming: number, page: number, pageSize: number): DatePageSplit {
  const start = (page - 1) * pageSize
  const end = start + pageSize - 1

  const upcoming = start < countUpcoming ? { start, end: Math.min(end, countUpcoming - 1) } : null

  const ongoingStart = Math.max(start, countUpcoming) - countUpcoming
  const ongoingEnd = end - countUpcoming
  const ongoing = ongoingEnd >= 0 && ongoingEnd >= ongoingStart ? { start: ongoingStart, end: ongoingEnd } : null

  return { upcoming, ongoing }
}

/**
 * One page of directory rows, matching `filters`, with DB-side filtering/
 * sorting/pagination. No client-side filtering happens anywhere in this
 * function — every predicate above is a Postgres `.eq/.in/.gte/.lte/.textSearch`.
 */
export async function queryDirectory(
  supabase: SupabaseClient,
  filters: Partial<DirectoryFilters> = {}
): Promise<DirectoryPage> {
  const f: DirectoryFilters = { ...DEFAULT_FILTERS, ...filters }
  const rawSpecialty = expandSpecialtyFilter(f.specialty)

  const pageSize = f.pageSize > 0 ? f.pageSize : DEFAULT_FILTERS.pageSize
  const page = f.page > 0 ? f.page : 1
  const start = (page - 1) * pageSize

  // Relevance needs a search term; without one it is just the date sort.
  const sort: DirectorySort = f.sort === 'relevance' && !f.q.trim() ? 'date' : f.sort

  if (sort === 'relevance') {
    const ranked = await queryRelevance(supabase, f, rawSpecialty, page, pageSize)
    if (ranked) return ranked
    // RPC not deployed here: fall through to the date sort rather than failing the directory.
  }

  if (sort !== 'date' && sort !== 'relevance') {
    function build(useIlikeSearch: boolean) {
      let query = supabase.from('directory_events').select('*', { count: 'exact' })
      query = applyFilters(query, f, rawSpecialty, useIlikeSearch)

      if (sort === 'newest') {
        query = query.order('created_at', { ascending: false })
      } else if (sort === 'deadline') {
        // Open abstract deadlines first, soonest first; events without an open deadline after,
        // by start date (deadline_sort_key is NULL unless abstracts are open and not yet passed).
        query = query
          .order('deadline_sort_key', { ascending: true, nullsFirst: false })
          .order('start_date', { ascending: true, nullsFirst: false })
          .order('id', { ascending: true })
      } else {
        // Cheapest first on the GBP equivalent (comparable across currencies). Unknown pricing
        // sorts last regardless of direction: NULLs last on ASC with nullsFirst false.
        query = query.order('price_from_gbp', { ascending: true, nullsFirst: false }).order('id', { ascending: true })
      }
      return query.range(start, start + pageSize - 1)
    }

    let { data, error, count } = await build(false)
    // search_vector / directory_events may not exist yet if the migration
    // hasn't been applied to this environment — degrade to ilike rather
    // than hard-failing the whole directory. See module doc comment.
    if (error && f.q.trim() && /search_vector|column .* does not exist/i.test(error.message)) {
      ;({ data, error, count } = await build(true))
    }
    if (error) throw error

    const rows = ((data ?? []) as DirectoryEventRow[]).map((r) => directoryEventForFilters(r, f.region))
    return { rows, total: count ?? 0, page, pageSize }
  }

  // --- Default 'date' sort: upcoming group, then ongoing group — see splitDatePage's doc comment.
  const today = new Date().toISOString().slice(0, 10)
  let useIlikeSearch = false

  function withGroup(query: ReturnType<typeof applyFilters>, which: 'upcoming' | 'ongoing') {
    // Undated rows (start_date IS NULL — "Date TBC") match NEITHER
    // `gte(start_date, today)` NOR `lt(start_date, today)`, so without the
    // explicit `.is.null` branch here they silently vanished from both
    // groups entirely (and from `total`). They belong in "upcoming" (never
    // "ongoing" — there's no start to have passed), sorted after every dated
    // row via `nullsFirst: false` on the fetch below, same as before this split existed.
    return which === 'upcoming' ? query.or(`start_date.gte.${today},start_date.is.null`) : query.lt('start_date', today).gte('end_date', today)
  }

  async function countGroup(which: 'upcoming' | 'ongoing'): Promise<number> {
    function build(useIlike: boolean) {
      let query = supabase.from('directory_events').select('*', { count: 'exact', head: true })
      query = applyFilters(query, f, rawSpecialty, useIlike)
      return withGroup(query, which)
    }
    let { count, error } = await build(useIlikeSearch)
    if (error && f.q.trim() && /search_vector|column .* does not exist/i.test(error.message)) {
      useIlikeSearch = true
      ;({ count, error } = await build(true))
    }
    if (error) throw error
    return count ?? 0
  }

  async function fetchGroup(which: 'upcoming' | 'ongoing', range: { start: number; end: number } | null): Promise<DirectoryEventRow[]> {
    if (!range) return []
    let query = supabase.from('directory_events').select('*')
    query = applyFilters(query, f, rawSpecialty, useIlikeSearch)
    query = withGroup(query, which)
    query = query.order(which === 'upcoming' ? 'start_date' : 'end_date', { ascending: true, nullsFirst: false })
    const { data, error } = await query.range(range.start, range.end)
    if (error) throw error
    return (data ?? []) as DirectoryEventRow[]
  }

  // Count upcoming first so it decides `useIlikeSearch` before ongoing's
  // count/fetch run — both groups share the same search term either way.
  const countUpcoming = await countGroup('upcoming')
  const countOngoing = await countGroup('ongoing')
  const total = countUpcoming + countOngoing
  const split = splitDatePage(countUpcoming, page, pageSize)

  const [upcomingRows, ongoingRows] = await Promise.all([fetchGroup('upcoming', split.upcoming), fetchGroup('ongoing', split.ongoing)])

  const rows = [...upcomingRows, ...ongoingRows].map((r) => directoryEventForFilters(r, f.region))
  return { rows, total, page, pageSize }
}

/**
 * Filter parameters shared by directory_facets and directory_relevance_ids (identical names).
 * Legacy p_country / p_price are deliberately null: scope and band replace them.
 */
function rpcFilterParams(f: DirectoryFilters, rawSpecialty: string[]) {
  const { from, to } = effectiveDateRange(f)
  return {
    p_date_from: from,
    p_date_to: to,
    p_format: f.format.length ? f.format : null,
    p_type: f.type.length ? f.type : null,
    p_specialty_raw: rawSpecialty.length ? rawSpecialty : null,
    p_region: f.region.length ? f.region : null,
    p_country: null,
    p_price: null,
    p_society: f.society.length ? f.society : null,
    p_cpd: f.cpd ? true : null,
    p_abstracts_open: f.abstractsOpen ? true : null,
    p_non_clinical: f.nonClinical,
    p_scope: f.scope,
    p_country_name: f.countryName.length ? f.countryName : null,
    p_band: f.price === 'any' ? null : f.price,
  }
}

/**
 * Relevance order: the RPC returns the ids of one page best-match first (name hit boost, then
 * ts_rank), with the matching total on every row. The rows themselves are then fetched by id from
 * the view and put back into the RPC's order client-side (an `.in('id', ...)` select has no order).
 * Returns null when the RPC does not exist in this environment (PGRST202) so the caller can fall back.
 */
let relevanceFallbackWarned = false
async function queryRelevance(
  supabase: SupabaseClient,
  f: DirectoryFilters,
  rawSpecialty: string[],
  page: number,
  pageSize: number
): Promise<DirectoryPage | null> {
  const { data, error } = await supabase.rpc('directory_relevance_ids', {
    p_q: f.q.trim(),
    ...rpcFilterParams(f, rawSpecialty),
    p_early_bird_soon: f.earlyBirdSoon,
    p_limit: pageSize,
    p_offset: (page - 1) * pageSize,
  })
  if (error) {
    if (error.code === 'PGRST202') {
      if (!relevanceFallbackWarned) {
        relevanceFallbackWarned = true
        console.warn('[directory] relevance RPC missing (PGRST202); falling back to date order')
      }
      return null
    }
    throw error
  }
  const hits = (data ?? []) as { id: number; total: number | string }[]
  if (!hits.length) return { rows: [], total: 0, page, pageSize }
  const total = Number(hits[0].total) || hits.length
  const ids = hits.map((h) => h.id)

  const { data: rowData, error: rowError } = await supabase.from('directory_events').select('*').in('id', ids)
  if (rowError) throw rowError
  const byId = new Map(((rowData ?? []) as DirectoryEventRow[]).map((r) => [r.id, r]))
  const rows = ids.flatMap((id) => {
    const r = byId.get(id)
    return r ? [directoryEventForFilters(r, f.region)] : []
  })
  return { rows, total, page, pageSize }
}

export interface DirectoryFacets {
  format: Record<string, number>
  type: Record<string, number>
  region: Record<string, number>
  society: Record<string, number>
  cpd: Record<string, number>
  /** Events per place scope: online / uk / international / unknown. */
  scope: Record<string, number>
  /** International countries (canonical names) with event counts. */
  countryName: Record<string, number>
  /** GBP price bands: free / under-100 / 100-300 / 300-500 / over-500 / unknown. */
  band: Record<string, number>
  /** Non-clinical events matching every other active filter (label of the toggle). */
  nonClinical: number
  /** Events whose next early-bird price ends in the next 14 days, under every other active filter. */
  earlyBirdSoon: number | null
  /** Societies with at least one live event (clinical unless the toggle is on); null if the RPC predates it. */
  societiesLive: number | null
  /** Rolled up from raw DB values to canonical parent slugs — see below. */
  specialty: Record<string, number>
}

/**
 * Facet counts via the `directory_facets` RPC (standard faceting: each
 * facet's counts reflect every OTHER active filter, not its own). The RPC
 * returns raw specialty-value counts (it has no concept of the TS-only
 * taxonomy); this function rolls those up into canonical parent slugs
 * before returning, since that's what the specialty filter UI renders.
 */
export async function queryFacets(
  supabase: SupabaseClient,
  filters: Partial<DirectoryFilters> = {}
): Promise<DirectoryFacets> {
  const f: DirectoryFilters = { ...DEFAULT_FILTERS, ...filters }
  const rawSpecialty = expandSpecialtyFilter(f.specialty)

  const { data, error } = await supabase.rpc('directory_facets', {
    p_q: f.q.trim() || null,
    ...rpcFilterParams(f, rawSpecialty),
    p_early_bird_soon: f.earlyBirdSoon,
  })
  if (error) throw error

  const raw = (data ?? {}) as {
    format?: Record<string, number>
    type?: Record<string, number>
    region?: Record<string, number>
    society?: Record<string, number>
    cpd?: Record<string, number>
    specialtyRaw?: Record<string, number>
    non_clinical?: number
    scope?: Record<string, number>
    country_name?: Record<string, number>
    band?: Record<string, number>
    societies_live?: number
    early_bird_soon?: number
  }

  const specialty: Record<string, number> = {}
  for (const [rawValue, count] of Object.entries(raw.specialtyRaw ?? {})) {
    const { parent } = canonicalSpecialty(rawValue === 'unspecified' ? null : rawValue)
    specialty[parent] = (specialty[parent] ?? 0) + count
  }

  return {
    format: raw.format ?? {},
    type: raw.type ?? {},
    region: raw.region ?? {},
    society: raw.society ?? {},
    cpd: raw.cpd ?? {},
    scope: raw.scope ?? {},
    countryName: raw.country_name ?? {},
    band: raw.band ?? {},
    nonClinical: Number(raw.non_clinical ?? 0),
    earlyBirdSoon: typeof raw.early_bird_soon === 'number' ? raw.early_bird_soon : null,
    societiesLive: typeof raw.societies_live === 'number' ? raw.societies_live : null,
    specialty,
  }
}

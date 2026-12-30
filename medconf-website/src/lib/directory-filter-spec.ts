// src/lib/directory-filter-spec.ts
//
// The directory's WHERE clause as data (UX Brief E §3, E3.2 "saved search alert matches the same SQL as the
// directory query"). directoryFilterSpec() turns DirectoryFilters into an ordered list of PostgREST filter
// operations on the `directory_events` view; applyFilterSpec() applies them to a supabase-js query. The
// directory (directory-query.ts applyFilters) builds its queries through these two functions, and the saved-search
// alert job (medconf-scraper/fire_specialty_alerts.py `directory_filter_spec`) is a Python port of
// directoryFilterSpec that applies the same operations to the same view with the service role.
//
// Drift guard: src/lib/__tests__/fixtures/saved-search-vectors.json holds query strings with the expected spec
// (and the queries the alert job must refuse). src/lib/__tests__/saved-search-vectors.test.ts and
// medconf-scraper/test_e3_alerts.py both run every vector, so a change on one side only fails CI.
//
// Server-safe: no React, no 'use client'.

import type { DirectoryFilters, DatePreset } from './directory-query'
import { rawValuesForParent } from './taxonomy/specialties'
import { earlyBirdSoonWindow } from './reminders/labels'

/**
 * One PostgREST filter on `directory_events`. JSON-serialisable so the test vectors can hold it.
 *  - ['in', column, values]          column IN (values)
 *  - ['eq', column, value]           column = value
 *  - ['gte' | 'lte', column, value]  column >= / <= value
 *  - ['or', filter]                  PostgREST or=(filter)
 *  - ['fts', column, text]           websearch full-text search, config english (search_vector)
 */
export type FilterOp =
  | ['in', string, string[]]
  | ['eq', string, string | boolean]
  | ['gte', string, string]
  | ['lte', string, string]
  | ['or', string]
  | ['fts', string, string]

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

export function effectiveDateRange(f: Pick<DirectoryFilters, 'datePreset' | 'dateFrom' | 'dateTo'>, today = new Date()): { from: string | null; to: string | null } {
  if (f.datePreset) return resolveDatePreset(f.datePreset, today)
  return { from: f.dateFrom, to: f.dateTo }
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

/**
 * The raw `conferences.specialty` values for the chosen parent slugs (the taxonomy lives only in TS, see
 * directory-query.ts expandSpecialtyFilter). Order follows the slugs, then the taxonomy map.
 */
export function rawSpecialtyValues(parentSlugs: readonly string[]): string[] {
  return parentSlugs.flatMap((slug) => rawValuesForParent(slug))
}

/**
 * Every DirectoryFilters field except pagination and sort, as ordered PostgREST operations on `directory_events`.
 * `today` anchors the date presets and the early-bird window (default: now).
 */
export function directoryFilterSpec(f: DirectoryFilters, today: Date = new Date()): FilterOp[] {
  const ops: FilterOp[] = []
  const rawSpecialty = rawSpecialtyValues(f.specialty)

  if (f.format.length) ops.push(['in', 'event_format', [...f.format]])
  if (f.type.length) ops.push(['in', 'event_type', [...f.type]])
  if (rawSpecialty.length) ops.push(['in', 'specialty', rawSpecialty])
  if (f.region.length) ops.push(['or', regionOrFilter(f.region)])
  if (f.scope) ops.push(['eq', 'place_scope', f.scope])
  if (f.countryName.length) ops.push(['in', 'country', [...f.countryName]])
  if (!f.nonClinical) ops.push(['eq', 'is_non_clinical', false])
  if (f.society.length) ops.push(['in', 'society', [...f.society]])
  if (f.cpd) ops.push(['eq', 'cpd_accredited', true])
  if (f.abstractsOpen) ops.push(['eq', 'abstract_open', true])
  if (f.abstractsOpening) ops.push(['eq', 'abstract_opening_soon', true])
  if (f.earlyBirdSoon) {
    // Mirrors directory_facets: next_early_bird_deadline between today and today + 14 days, inclusive.
    const w = earlyBirdSoonWindow(today)
    ops.push(['gte', 'next_early_bird_deadline', w.from], ['lte', 'next_early_bird_deadline', w.to])
  }

  const { from, to } = effectiveDateRange(f, today)
  // Overlap semantics, not "starts inside the window": an event that started
  // before `from` but is still running through it (end_date >= from) must
  // stay — otherwise a long-running course/on-demand window vanishes from
  // "This month" the moment it's already begun. A null end_date is a
  // single/unknown-length event, so its own start_date stands in for its end.
  if (to) ops.push(['lte', 'start_date', to])
  if (from) ops.push(['or', `end_date.gte.${from},and(end_date.is.null,start_date.gte.${from})`])

  // Price band on the GBP-equivalent of the cheapest tier (view column price_band). 'unknown'
  // (no priced tier, or a currency with no rate) never matches a band; 'any' applies no filter.
  if (f.price !== 'any') ops.push(['eq', 'price_band', f.price])

  if (f.q.trim()) ops.push(['fts', 'search_vector', f.q.trim()])

  return ops
}

/**
 * Apply a spec to a supabase-js filter builder. `useIlikeSearch` swaps the full-text search for the ilike
 * fallback the directory uses when `search_vector` is missing (see directory-query.ts).
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function applyFilterSpec(query: any, ops: readonly FilterOp[], useIlikeSearch = false): any {
  let q = query
  for (const op of ops) {
    switch (op[0]) {
      case 'in':
        q = q.in(op[1], op[2])
        break
      case 'eq':
        q = q.eq(op[1], op[2])
        break
      case 'gte':
        q = q.gte(op[1], op[2])
        break
      case 'lte':
        q = q.lte(op[1], op[2])
        break
      case 'or':
        q = q.or(op[1])
        break
      case 'fts':
        q = useIlikeSearch ? q.or(ilikeOrFilter(op[2])) : q.textSearch(op[1], op[2], { type: 'websearch', config: 'english' })
        break
    }
  }
  return q
}

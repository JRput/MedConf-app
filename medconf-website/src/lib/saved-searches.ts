// src/lib/saved-searches.ts
//
// Saved directory searches (UX Brief E §3). Pure helpers + thin data functions over a structural Supabase
// client, so everything here is unit-testable without React. Server-safe (no 'use client').
//
// What is stored: `saved_searches.query` = the directory's own URL params, NORMALISED by
// normaliseSavedSearchQuery() (parseDirectoryUrl -> trimmed search text, known specialty slugs only, no sort /
// page / page size -> serializeDirectoryFilters). Opening a saved search is `/conferences?<query>`; the alert job
// (medconf-scraper/fire_specialty_alerts.py) turns the same string into the directory's filter spec
// (directory-filter-spec.ts) and refuses anything savedSearchProblem() refuses (shared test vectors:
// src/lib/__tests__/fixtures/saved-search-vectors.json).

import { DEFAULT_FILTERS, defaultSortFor, type DirectoryFilters } from './directory-query'
import { parseDirectoryUrl, serializeDirectoryFilters } from './directory-url'
import { SPECIALTY_PARENTS } from './taxonomy/specialties'
import { societyInfo } from './taxonomy/societies'
import { PRICE_BANDS } from './price-bands'

export const SAVED_SEARCH_LIMIT = 10
export const SAVED_SEARCH_NAME_MAX = 80
export const SAVED_SEARCH_QUERY_MAX = 2000

export const SAVED_SEARCH_LIMIT_MESSAGE = `You can save up to ${SAVED_SEARCH_LIMIT} searches — delete one to save another.`
export const SAVED_SEARCH_DUPLICATE_MESSAGE = 'You have already saved this search.'
export const SAVED_SEARCH_NAME_MESSAGE = `Give the search a name of up to ${SAVED_SEARCH_NAME_MAX} characters.`
export const SAVED_SEARCH_UNAVAILABLE_MESSAGE = 'Saved searches are not available right now. Please try again later.'
export const SAVED_SEARCH_GENERIC_ERROR = 'Could not save your search. Please try again.'
export const SAVED_SEARCH_EMPTY_HINT = 'Choose a filter or type a search first, then save it.'

export interface SavedSearch {
  id: string
  name: string
  query: string
  created_at: string
  last_alerted_at: string | null
}

const PARENT_SLUGS = new Set(SPECIALTY_PARENTS.map((p) => p.slug))
const SPECIALTY_LABEL = new Map(SPECIALTY_PARENTS.map((p) => [p.slug, p.label]))
const FORMAT_LABEL: Record<string, string> = { in_person: 'In person', online: 'Online', hybrid: 'Hybrid' }
const TYPE_LABEL: Record<string, string> = { conference: 'Conferences', course: 'Courses', workshop: 'Workshops', degree: 'Degrees' }
const DATE_PRESET_LABEL: Record<string, string> = { 'this-month': 'This month', 'next-3-months': 'Next 3 months', 'this-year': 'This year' }
const SCOPE_LABEL: Record<string, string> = { uk: 'UK', international: 'International', online: 'Online events' }
const PRICE_LABEL: Record<string, string> = Object.fromEntries(PRICE_BANDS.map((b) => [b.value, b.label]))

// ---------------------------------------------------------------------------------------------------------------
// Normalisation and the alertable-query rule (mirrored in fire_specialty_alerts.py saved_search_problem)
// ---------------------------------------------------------------------------------------------------------------

/** The filters a saved search keeps: trimmed text, known specialty slugs, default sort, first page. */
export function normaliseSavedSearchFilters(f: DirectoryFilters): DirectoryFilters {
  const q = f.q.trim()
  return {
    ...f,
    q,
    specialty: f.specialty.filter((s) => PARENT_SLUGS.has(s)),
    sort: defaultSortFor(q),
    page: DEFAULT_FILTERS.page,
    pageSize: DEFAULT_FILTERS.pageSize,
  }
}

/** The string stored in saved_searches.query. */
export function normaliseSavedSearchQuery(f: DirectoryFilters): string {
  return serializeDirectoryFilters(normaliseSavedSearchFilters(f)).toString()
}

/** True when the filters narrow the directory (a search term or any filter other than "include non-clinical"). */
export function hasSavableFilters(f: DirectoryFilters): boolean {
  const n = normaliseSavedSearchFilters(f)
  return !!(
    n.q ||
    n.datePreset ||
    n.dateFrom ||
    n.dateTo ||
    n.format.length ||
    n.type.length ||
    n.specialty.length ||
    n.region.length ||
    n.scope ||
    n.countryName.length ||
    n.price !== 'any' ||
    n.society.length ||
    n.cpd ||
    n.abstractsOpen ||
    n.abstractsOpening ||
    n.earlyBirdSoon
  )
}

const FORMATS = new Set(['in_person', 'online', 'hybrid'])
const TYPES = new Set(['conference', 'course', 'workshop', 'degree'])
const PRESETS = new Set(['this-month', 'next-3-months', 'this-year'])
const PRICES = new Set(['free', 'under-100', '100-300', '300-500', 'over-500'])
const SCOPES = new Set(['uk', 'international', 'online'])
const FLAGS = new Set(['nonclinical', 'cpd', 'abstractsOpen', 'abstractsOpening', 'earlybird'])
const CSV_KEYS = new Set(['format', 'type', 'specialty', 'region', 'countries', 'society'])
const ALLOWED_KEYS = new Set(['q', 'datePreset', 'dateFrom', 'dateTo', 'scope', 'price', ...CSV_KEYS, ...FLAGS])
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/
const PRINTABLE_ASCII = /^[!-~]+$/

/**
 * Why the alert job would refuse this stored query, or null when it can be matched exactly like the directory.
 * The job never broadens a search it cannot read: an unknown parameter, a repeated one, an empty value, a value the
 * directory would silently drop (unknown format / type / specialty / band / preset / malformed date), a preset
 * combined with explicit dates, or a query with no narrowing filter is refused. Same rules, same reason codes as
 * saved_search_problem() in medconf-scraper/fire_specialty_alerts.py.
 */
export function savedSearchProblem(query: string): string | null {
  if (!query || query.length > SAVED_SEARCH_QUERY_MAX || !PRINTABLE_ASCII.test(query) || query.startsWith('?')) return 'bad_query'
  const params = new URLSearchParams(query)
  const seen = new Set<string>()
  let narrowing = false
  for (const [key, rawValue] of params) {
    if (!ALLOWED_KEYS.has(key)) return 'unknown_param'
    if (seen.has(key)) return 'repeated_param'
    seen.add(key)
    const value = rawValue
    if (!value.trim()) return 'empty_value'
    if (CSV_KEYS.has(key)) {
      const items = value.split(',').map((s) => s.trim())
      if (items.some((s) => !s)) return 'empty_value'
      if (key === 'format' && items.some((s) => !FORMATS.has(s))) return 'bad_value'
      if (key === 'type' && items.some((s) => !TYPES.has(s))) return 'bad_value'
      if (key === 'specialty' && items.some((s) => !PARENT_SLUGS.has(s))) return 'bad_value'
    } else if (FLAGS.has(key)) {
      if (value !== '1') return 'bad_value'
    } else if (key === 'datePreset') {
      if (!PRESETS.has(value)) return 'bad_value'
    } else if (key === 'dateFrom' || key === 'dateTo') {
      if (!ISO_DATE.test(value)) return 'bad_value'
    } else if (key === 'scope') {
      if (!SCOPES.has(value)) return 'bad_value'
    } else if (key === 'price') {
      if (!PRICES.has(value)) return 'bad_value'
    }
    if (key !== 'nonclinical') narrowing = true
  }
  if (seen.has('datePreset') && (seen.has('dateFrom') || seen.has('dateTo'))) return 'preset_with_dates'
  if (!narrowing) return 'no_filter'
  return null
}

// ---------------------------------------------------------------------------------------------------------------
// Display
// ---------------------------------------------------------------------------------------------------------------

/** Plain-English parts of a search ("Oncology", "ESMO", "UK", "“immunotherapy”"), in the order a person reads them. */
export function describeFilters(f: DirectoryFilters): string[] {
  const parts: string[] = []
  const q = f.q.trim()
  if (q) parts.push(`“${q}”`)
  for (const s of f.specialty) parts.push(SPECIALTY_LABEL.get(s) ?? s)
  for (const s of f.society) parts.push(societyInfo(s)?.short ?? s)
  for (const t of f.type) parts.push(TYPE_LABEL[t] ?? t)
  for (const v of f.format) parts.push(FORMAT_LABEL[v] ?? v)
  if (f.scope) parts.push(SCOPE_LABEL[f.scope] ?? f.scope)
  for (const r of f.region) parts.push(r)
  for (const c of f.countryName) parts.push(c)
  if (f.datePreset) parts.push(DATE_PRESET_LABEL[f.datePreset])
  else if (f.dateFrom || f.dateTo) parts.push(f.dateFrom && f.dateTo ? `${f.dateFrom} to ${f.dateTo}` : f.dateFrom ? `From ${f.dateFrom}` : `Until ${f.dateTo}`)
  if (f.price !== 'any') parts.push(PRICE_LABEL[f.price] ?? f.price)
  if (f.cpd) parts.push('CPD accredited')
  if (f.abstractsOpen) parts.push('Abstracts open')
  if (f.abstractsOpening) parts.push('Abstracts opening soon')
  if (f.earlyBirdSoon) parts.push('Early bird ending soon')
  if (f.nonClinical) parts.push('Including non-clinical')
  return parts
}

function truncate(s: string, max: number): string {
  if (s.length <= max) return s
  return `${s.slice(0, max - 1).trimEnd()}…`
}

/** The name the save dialog suggests: the active filters joined with " · ", at most 80 characters. */
export function defaultSavedSearchName(f: DirectoryFilters): string {
  const parts = describeFilters(normaliseSavedSearchFilters(f))
  return truncate(parts.join(' · ') || 'My search', SAVED_SEARCH_NAME_MAX)
}

/** One-line summary of a stored query for the Settings list. */
export function describeSavedSearchQuery(query: string): string {
  return describeFilters(parseDirectoryUrl(query)).join(' · ')
}

/** Where "Open" goes: the directory with the stored filters, re-normalised so nothing unexpected is carried. */
export function savedSearchHref(query: string, extra?: { sort?: 'newest' }): string {
  const f = normaliseSavedSearchFilters(parseDirectoryUrl(query))
  const p = serializeDirectoryFilters(extra?.sort ? { ...f, sort: extra.sort } : f)
  const qs = p.toString()
  return qs ? `/conferences?${qs}` : '/conferences'
}

/** A name the database will accept (1..80 characters after trimming), or null. */
export function cleanSavedSearchName(name: string): string | null {
  const t = name.trim().replace(/\s+/g, ' ')
  if (!t || t.length > SAVED_SEARCH_NAME_MAX) return null
  return t
}

// ---------------------------------------------------------------------------------------------------------------
// Errors and data access
// ---------------------------------------------------------------------------------------------------------------

type PgError = { code?: string; message?: string } | null | undefined

/** Friendly copy for a database error. Never the raw message. */
export function savedSearchErrorMessage(error: PgError): string {
  const code = error?.code ?? ''
  const message = error?.message ?? ''
  if (code === 'MC010' || message.includes('saved_search_limit')) return SAVED_SEARCH_LIMIT_MESSAGE
  if (code === '23505') return SAVED_SEARCH_DUPLICATE_MESSAGE
  if (code === '23514') return SAVED_SEARCH_NAME_MESSAGE
  if (code === '42P01' || code === 'PGRST205' || code === 'PGRST204') return SAVED_SEARCH_UNAVAILABLE_MESSAGE
  return SAVED_SEARCH_GENERIC_ERROR
}

type Result<T> = { data: T; error: null } | { data: null; error: string }

// Minimal structural client so the functions are testable with a fake.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Client = { from: (table: string) => any }

export async function listSavedSearches(supabase: Client, userId: string): Promise<Result<SavedSearch[]>> {
  try {
    const { data, error } = await supabase
      .from('saved_searches')
      .select('id, name, query, created_at, last_alerted_at')
      .eq('user_id', userId)
      .order('created_at', { ascending: true })
    if (error) return { data: null, error: savedSearchErrorMessage(error) }
    return { data: (data ?? []) as SavedSearch[], error: null }
  } catch {
    return { data: null, error: SAVED_SEARCH_GENERIC_ERROR }
  }
}

export async function createSavedSearch(
  supabase: Client,
  userId: string,
  name: string,
  filters: DirectoryFilters
): Promise<Result<SavedSearch>> {
  const clean = cleanSavedSearchName(name)
  if (!clean) return { data: null, error: SAVED_SEARCH_NAME_MESSAGE }
  if (!hasSavableFilters(filters)) return { data: null, error: SAVED_SEARCH_EMPTY_HINT }
  const query = normaliseSavedSearchQuery(filters)
  if (query.length > SAVED_SEARCH_QUERY_MAX) return { data: null, error: 'This search is too long to save. Remove a few filters and try again.' }
  try {
    const { data, error } = await supabase
      .from('saved_searches')
      .insert({ user_id: userId, name: clean, query })
      .select('id, name, query, created_at, last_alerted_at')
      .single()
    if (error) return { data: null, error: savedSearchErrorMessage(error) }
    return { data: data as SavedSearch, error: null }
  } catch {
    return { data: null, error: SAVED_SEARCH_GENERIC_ERROR }
  }
}

export async function renameSavedSearch(supabase: Client, userId: string, id: string, name: string): Promise<Result<true>> {
  const clean = cleanSavedSearchName(name)
  if (!clean) return { data: null, error: SAVED_SEARCH_NAME_MESSAGE }
  try {
    const { error } = await supabase.from('saved_searches').update({ name: clean }).eq('id', id).eq('user_id', userId)
    if (error) return { data: null, error: error.code === '23514' ? SAVED_SEARCH_NAME_MESSAGE : 'Could not rename the search. Please try again.' }
    return { data: true, error: null }
  } catch {
    return { data: null, error: 'Could not rename the search. Please try again.' }
  }
}

export async function deleteSavedSearch(supabase: Client, userId: string, id: string): Promise<Result<true>> {
  try {
    const { error } = await supabase.from('saved_searches').delete().eq('id', id).eq('user_id', userId)
    if (error) return { data: null, error: 'Could not delete the search. Please try again.' }
    return { data: true, error: null }
  } catch {
    return { data: null, error: 'Could not delete the search. Please try again.' }
  }
}

// src/lib/for-you.ts
//
// The directory's "For you" tab (UX Brief E §1, owner decision 8: a separate tab, "All" stays the default).
// Pure rules only — the Supabase queries live in for-you-query.ts. Server-safe (no 'use client'); the client
// directory imports the view helpers and the explanation text from here too.
//
// THE UNION RULE (E1.2). An event is "for you" when it passes EVERY filter currently set in the directory (the tab
// switch keeps them, E1.1) AND it is upcoming or ongoing (upcomingOp: the All tab's upcoming group plus its ongoing group, undated included) AND at least one of:
//   1. its specialty is under the profile specialty or one of the (up to 3) additional specialties;
//   2. its society is one the user follows;
//   3. it matches one of the user's saved searches, with exactly the directory's filters for that search (the shared
//      builder directoryFilterSpec(), the same one the saved-search alert uses). A stored query the alert job would
//      refuse (savedSearchProblem: unknown parameter, no narrowing filter, ...) is skipped, never widened.
// Non-clinical events are excluded unless the user switched "Non-clinical" on in the directory, or (branches 1 and 2,
// mirroring the new-event alert) one of their specialties is leadership-management, or (branch 3) that saved search
// itself includes non-clinical events.
//
// Each branch is ONE list of PostgREST operations on `directory_events` (forYouBranches); for-you-query.ts runs every
// branch, merges the ids and orders them (compareForYou): home region first (or home country), then the rest of the
// UK when home is a UK region, then everything else; within a tier by start date, then id.

import type { DirectoryFilters } from './directory-query'
import { directoryFilterSpec, rawSpecialtyValues, type FilterOp } from './directory-filter-spec'
import { parseDirectoryUrl } from './directory-url'
import { normaliseSavedSearchFilters, savedSearchProblem } from './saved-searches'
import { homePlaceLabel, specialtyLabel, type HomePlace, NO_HOME } from './profile/home-region'

export type DirectoryView = 'all' | 'foryou'
export const VIEW_PARAM = 'view'
export const FOR_YOU_VALUE = 'foryou'
export const NON_CLINICAL_SPECIALTY = 'leadership-management'

/** "All" unless the URL says exactly view=foryou (E1.4: All is the default on first load). */
export function parseDirectoryView(params: { get(name: string): string | null } | null | undefined): DirectoryView {
  return params?.get(VIEW_PARAM) === FOR_YOU_VALUE ? 'foryou' : 'all'
}

/** Add (or remove) the view parameter on a directory query string, leaving every filter parameter as it is. */
export function withView(params: URLSearchParams, view: DirectoryView): URLSearchParams {
  const p = new URLSearchParams(params)
  p.delete(VIEW_PARAM)
  if (view === 'foryou') p.set(VIEW_PARAM, FOR_YOU_VALUE)
  return p
}

export interface ForYouSearch {
  id: string
  name: string
  query: string
}

export interface ForYouBasis {
  /** Parent slugs: the profile specialty first (when set), then the additional ones. */
  specialties: string[]
  /** True when the profile specialty itself is set (the empty-state prompt is about it). */
  hasPrimarySpecialty: boolean
  /** Followed society codes. */
  societies: string[]
  /** Saved searches the directory filters can read exactly. */
  searches: ForYouSearch[]
  home: HomePlace
}

export const EMPTY_BASIS: ForYouBasis = { specialties: [], hasPrimarySpecialty: false, societies: [], searches: [], home: NO_HOME }

/** Nothing to base the tab on: no specialty of any kind, no follows, no usable saved search. */
export function isBasisEmpty(b: ForYouBasis): boolean {
  return b.specialties.length === 0 && b.societies.length === 0 && b.searches.length === 0
}

/** Build the basis from already-clean parts (see for-you-query.ts loadForYouBasis). */
export function buildForYouBasis(input: {
  primarySpecialty: string | null
  extraSpecialties: string[]
  follows: string[]
  searches: ForYouSearch[]
  home: HomePlace
}): ForYouBasis {
  const specialties: string[] = []
  for (const s of [input.primarySpecialty, ...input.extraSpecialties]) {
    if (s && s !== 'other' && !specialties.includes(s)) specialties.push(s)
  }
  const societies = [...new Set(input.follows.filter((c) => typeof c === 'string' && c.trim() && c !== 'Community'))].sort()
  const searches = input.searches.filter((s) => savedSearchProblem(s.query) === null)
  return { specialties, hasPrimarySpecialty: !!input.primarySpecialty && input.primarySpecialty !== 'other', societies, searches, home: input.home }
}

export type ForYouBranchKind = 'specialty' | 'society' | 'saved_search'

export interface ForYouBranch {
  kind: ForYouBranchKind
  /** Saved-search id for kind 'saved_search'. */
  id?: string
  ops: FilterOp[]
}

/** YYYY-MM-DD of `today` in UTC (the same "today" queryDirectory uses for its upcoming / ongoing split). */
export function isoToday(today: Date): string {
  return today.toISOString().slice(0, 10)
}

/**
 * The All tab's "upcoming" group, exactly as directory-query.ts `withGroup('upcoming')` plus its "ongoing" group:
 * starts today or later, OR has no start date (Date TBC; sorted last by compareForYou), OR has already started and has
 * not ended (end_date >= today). Course hubs with local centres (no dates) and multi-day events in progress stay in.
 */
export function upcomingOp(todayIso: string): FilterOp {
  return ['or', `start_date.gte.${todayIso},start_date.is.null,and(start_date.lt.${todayIso},end_date.gte.${todayIso})`]
}

/**
 * One operation list per branch of the union rule. Every list = the directory's own filters (the shared builder,
 * minus its non-clinical operation, which is re-added per branch) + the branch's own condition + upcoming only.
 */
export function forYouBranches(basis: ForYouBasis, f: DirectoryFilters, today: Date = new Date()): ForYouBranch[] {
  // The directory's filters without the non-clinical op (directoryFilterSpec adds it only when nonClinical is false).
  const base = directoryFilterSpec({ ...f, nonClinical: true }, today)
  const upcoming = upcomingOp(isoToday(today))
  const hideNonClinical: FilterOp = ['eq', 'is_non_clinical', false]
  const leadership = basis.specialties.includes(NON_CLINICAL_SPECIALTY)
  const nc = (allowedByProfile: boolean): FilterOp[] => (f.nonClinical || allowedByProfile ? [] : [hideNonClinical])

  const branches: ForYouBranch[] = []
  const raw = rawSpecialtyValues(basis.specialties)
  if (raw.length) branches.push({ kind: 'specialty', ops: [...base, ['in', 'specialty', raw], ...nc(leadership), upcoming] })
  if (basis.societies.length) branches.push({ kind: 'society', ops: [...base, ['in', 'society', [...basis.societies]], ...nc(leadership), upcoming] })
  for (const s of basis.searches) {
    if (savedSearchProblem(s.query) !== null) continue
    const savedFilters = normaliseSavedSearchFilters(parseDirectoryUrl(s.query))
    // The search's own spec hides non-clinical unless the search itself, or the directory's Non-clinical switch, includes them.
    const saved = directoryFilterSpec({ ...savedFilters, nonClinical: true }, today)
    branches.push({ kind: 'saved_search', id: s.id, ops: [...base, ...saved, ...nc(f.nonClinical || savedFilters.nonClinical), upcoming] })
  }
  return branches
}

/** The columns the ordering needs (a light first pass over every candidate). */
export interface ForYouCandidate {
  id: number
  start_date: string | null
  region?: string | null
  location_regions?: string[] | null
  place_scope?: string | null
  country?: string | null
}

/**
 * 0 = in the home region (a course whose sessions include it counts) or the home country; 1 = elsewhere in the UK
 * (home is a UK region); 2 = everything else, online events included. No home set: every event is 0.
 */
export function homeRank(row: ForYouCandidate, home: HomePlace): number {
  if (home.kind === 'uk') {
    if (row.region === home.region || (row.location_regions ?? []).includes(home.region)) return 0
    if (row.place_scope === 'uk') return 1
    return 2
  }
  if (home.kind === 'abroad') return row.country === home.country ? 0 : 1
  return 0
}

/** Home tier, then start date (soonest first), then id — a total order, so paging is stable. */
export function compareForYou(home: HomePlace): (a: ForYouCandidate, b: ForYouCandidate) => number {
  return (a, b) => {
    const r = homeRank(a, home) - homeRank(b, home)
    if (r) return r
    const da = a.start_date ?? '9999-12-31'
    const db = b.start_date ?? '9999-12-31'
    if (da !== db) return da < db ? -1 : 1
    return a.id - b.id
  }
}

/** What the tab tells the user about itself (sent to the client; no ids, no queries). */
export interface ForYouSummary {
  specialtyLabels: string[]
  hasPrimarySpecialty: boolean
  followCount: number
  searchCount: number
  homeLabel: string | null
  /** "London", "France": the place shown first, or null. */
  homeFirst: string | null
  homeIsUk: boolean
  empty: boolean
  /** A branch hit the candidate cap: the list may be incomplete. */
  truncated: boolean
}

export function forYouSummary(b: ForYouBasis, truncated = false): ForYouSummary {
  return {
    specialtyLabels: b.specialties.map(specialtyLabel),
    hasPrimarySpecialty: b.hasPrimarySpecialty,
    followCount: b.societies.length,
    searchCount: b.searches.length,
    homeLabel: homePlaceLabel(b.home),
    homeFirst: b.home.kind === 'uk' ? b.home.region : b.home.kind === 'abroad' ? b.home.country : null,
    homeIsUk: b.home.kind === 'uk',
    empty: isBasisEmpty(b),
    truncated,
  }
}

function joinList(parts: string[]): string {
  if (parts.length <= 1) return parts.join('')
  return `${parts.slice(0, -1).join(', ')} and ${parts[parts.length - 1]}`
}

/** "Based on Oncology, Cardiology and 2 followed societies" (null when there is nothing to base it on). */
export function forYouExplanation(s: ForYouSummary): string | null {
  const parts = [...s.specialtyLabels]
  if (s.followCount) parts.push(`${s.followCount} followed ${s.followCount === 1 ? 'society' : 'societies'}`)
  if (s.searchCount) parts.push(`${s.searchCount} saved ${s.searchCount === 1 ? 'search' : 'searches'}`)
  if (!parts.length) return null
  return `Based on ${joinList(parts)}`
}

/** "Events in London first, then the rest of the UK" / "Events in France first" / null. */
export function forYouOrderNote(s: ForYouSummary): string | null {
  if (!s.homeFirst) return null
  return s.homeIsUk ? `Events in ${s.homeFirst} first, then the rest of the UK` : `Events in ${s.homeFirst} first`
}

// src/lib/for-you-query.ts
//
// Data access for the directory's "For you" tab (rules: ./for-you.ts). Server-safe (no 'use client'); called by the
// server-rendered first page (app/conferences/page.tsx) and the client's re-fetches (app/api/directory/route.ts), both
// with the signed-in user's own session, so the profile / follows / saved searches are read under their owner-only RLS.
//
// Paging (Level 2, recorded on MISSION_BOARD_UX_E.md): the union cannot be one PostgREST request (each saved search is
// its own AND-list, and the order depends on the user's home region), so
//   1. each branch (specialty / followed societies / each saved search, <= 12 branches) is fetched as LIGHT candidate
//      rows (id + the ordering columns), 1000 per request (the PostgREST cap), at most CANDIDATE_CAP per branch;
//   2. the candidates are merged by id and sorted (home tier, start date, id: a total order);
//   3. the requested page is sliced from that list and only those ids are fetched in full.
// `total` is the merged count, so pagination is exact; if a branch reaches the cap the result is flagged `truncated`
// (the whole live directory is ~2,000 events, so the cap is a guard, not a limit users meet).

import type { SupabaseClient } from '@supabase/supabase-js'
import { DEFAULT_FILTERS, type DirectoryFacets, type DirectoryFilters, type DirectoryPage } from './directory-query'
import { queryFacets } from './directory-query'
import { applyFilterSpec } from './directory-filter-spec'
import { directoryEventForFilters, type DirectoryEventRow } from './directory'
import { attachHeadlines, emptyDirectory } from './directory-source'
import type { Grade } from './grade-pricing'
import { listFollows } from './follows'
import { listSavedSearches } from './saved-searches'
import { cleanExtraSpecialties, homePlaceFromRow, profileSpecialtySlug } from './profile/home-region'
import {
  EMPTY_BASIS,
  buildForYouBasis,
  compareForYou,
  forYouBranches,
  forYouSummary,
  isBasisEmpty,
  type ForYouBasis,
  type ForYouCandidate,
  type ForYouSummary,
} from './for-you'

export const CANDIDATE_PAGE = 1000
export const CANDIDATE_CAP = 3000
const CANDIDATE_COLS = 'id, start_date, region, location_regions, place_scope, country'

export class ForYouProfileError extends Error {}

/**
 * The user's basis: profile specialty + additional specialties + home place (one `select('*')` so a database without
 * the Brief E §1 columns yet still answers), followed societies and saved searches. A profile, follows or
 * saved-search read failure throws (the tab then shows its error state with Try again); no rows is just empty.
 */
export async function loadForYouBasis(supabase: SupabaseClient, userId: string): Promise<ForYouBasis> {
  const [profileRes, follows, searches] = await Promise.all([
    supabase.from('user_profiles').select('*').eq('id', userId).maybeSingle(),
    listFollows(supabase, userId),
    listSavedSearches(supabase, userId),
  ])
  if (profileRes.error) throw new ForYouProfileError('profile_unavailable')
  // A follows / saved-search read error is thrown too: silently dropping those branches would show the wrong
  // (empty) state. A genuinely empty result (no rows) is fine.
  if (follows.error !== null) throw new ForYouProfileError('follows_unavailable')
  if (searches.error !== null) throw new ForYouProfileError('searches_unavailable')
  const row = (profileRes.data ?? null) as Record<string, unknown> | null
  const specialtyRaw = typeof row?.specialty === 'string' ? row.specialty : null
  return buildForYouBasis({
    primarySpecialty: profileSpecialtySlug(specialtyRaw),
    extraSpecialties: cleanExtraSpecialties(row?.extra_specialties, specialtyRaw),
    follows: follows.data,
    searches: searches.data.map((s) => ({ id: s.id, name: s.name, query: s.query })),
    home: homePlaceFromRow(row as { home_region?: unknown; home_country?: unknown } | null),
  })
}

function searchVectorMissing(error: { message?: string } | null | undefined): boolean {
  return !!error && /search_vector|column .* does not exist/i.test(error.message ?? '')
}

/** Every candidate of one branch, paged past the 1000-row cap, at most CANDIDATE_CAP. */
async function fetchBranch(
  supabase: SupabaseClient,
  ops: Parameters<typeof applyFilterSpec>[1],
  hasSearch: boolean
): Promise<{ rows: ForYouCandidate[]; capped: boolean }> {
  const rows: ForYouCandidate[] = []
  let useIlike = false
  for (let start = 0; start < CANDIDATE_CAP; start += CANDIDATE_PAGE) {
    const build = (ilike: boolean) =>
      applyFilterSpec(supabase.from('directory_events').select(CANDIDATE_COLS), ops, ilike)
        .order('start_date', { ascending: true })
        .order('id', { ascending: true })
        .range(start, start + CANDIDATE_PAGE - 1)
    let { data, error } = await build(useIlike)
    if (error && hasSearch && !useIlike && searchVectorMissing(error)) {
      useIlike = true
      ;({ data, error } = await build(true))
    }
    if (error) throw error
    const page = (data ?? []) as ForYouCandidate[]
    rows.push(...page)
    if (page.length < CANDIDATE_PAGE) return { rows, capped: false }
  }
  return { rows, capped: true }
}

export interface ForYouPage extends DirectoryPage {
  truncated: boolean
}

/** One page of the For you list for `basis` under the directory's current filters. */
export async function queryForYou(
  supabase: SupabaseClient,
  filters: Partial<DirectoryFilters>,
  basis: ForYouBasis,
  today: Date = new Date()
): Promise<ForYouPage> {
  const f: DirectoryFilters = { ...DEFAULT_FILTERS, ...filters }
  const pageSize = f.pageSize > 0 ? f.pageSize : DEFAULT_FILTERS.pageSize
  const page = f.page > 0 ? f.page : 1
  if (isBasisEmpty(basis)) return { rows: [], total: 0, page, pageSize, truncated: false }

  const branches = forYouBranches(basis, f, today)
  const hasSearch = !!f.q.trim()
  const results = await Promise.all(
    branches.map((b) => fetchBranch(supabase, b.ops, hasSearch || (b.kind === 'saved_search' && b.ops.some((op) => op[0] === 'fts'))))
  )

  const byId = new Map<number, ForYouCandidate>()
  let truncated = false
  for (const r of results) {
    truncated = truncated || r.capped
    for (const c of r.rows) if (!byId.has(c.id)) byId.set(c.id, c)
  }
  const ordered = [...byId.values()].sort(compareForYou(basis.home))
  const total = ordered.length
  const start = (page - 1) * pageSize
  const ids = ordered.slice(start, start + pageSize).map((c) => c.id)
  if (!ids.length) return { rows: [], total, page, pageSize, truncated }

  const { data, error } = await supabase.from('directory_events').select('*').in('id', ids)
  if (error) throw error
  const full = new Map(((data ?? []) as DirectoryEventRow[]).map((r) => [r.id, r]))
  const rows = ids.flatMap((id) => {
    const r = full.get(id)
    return r ? [directoryEventForFilters(r, f.region)] : []
  })
  return { rows, total, page, pageSize, truncated }
}

/**
 * The For you tab's page + the directory facets (the sidebar's options and counts are the All tab's for the same
 * filters — the tab says so) + the summary for the explanation line. Fixture mode (dev only) has no profile data:
 * it answers an empty tab.
 */
export async function resolveForYou(
  supabase: SupabaseClient,
  userId: string,
  filters: Partial<DirectoryFilters>,
  opts: { fixture: boolean; wantFacets: boolean; withHeadlines?: boolean; today?: Date; grade?: Grade | null | Promise<Grade | null> }
): Promise<{ page: DirectoryPage; facets: DirectoryFacets | null; usedFixture: boolean; forYou: ForYouSummary }> {
  if (opts.fixture) {
    const empty = emptyDirectory(filters, opts.wantFacets)
    return { page: empty.page, facets: empty.facets, usedFixture: true, forYou: forYouSummary(EMPTY_BASIS) }
  }
  const basis = await loadForYouBasis(supabase, userId)
  const [page, facets] = await Promise.all([
    queryForYou(supabase, filters, basis, opts.today),
    opts.wantFacets ? queryFacets(supabase, filters) : Promise.resolve(null),
  ])
  const { truncated, ...plain } = page
  const withHeadlines = opts.withHeadlines ? await attachHeadlines(supabase, plain, { grade: opts.grade }) : plain
  return { page: withHeadlines, facets, usedFixture: false, forYou: forYouSummary(basis, truncated) }
}

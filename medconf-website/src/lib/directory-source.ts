// src/lib/directory-source.ts
//
// The ONE place that branches between the real `directory_events`/
// `directory_facets()` query path (directory-query.ts) and the dev fixture
// (__fixtures__/directory.ts). Used by both the API route
// (app/api/directory/route.ts) and the server-rendered first page
// (app/conferences/page.tsx) so they can't drift.
//
// Fixture mode is on when `?fixture=1` is in the URL, or
// NEXT_PUBLIC_DIRECTORY_FIXTURE=1 is set — see the W2b mission brief. Delete
// this branch (and __fixtures__/directory.ts) once the directory query layer
// migration is confirmed applied everywhere and the real path has been
// re-verified against it.

import type { SupabaseClient } from '@supabase/supabase-js'
import { DEFAULT_FILTERS, queryDirectory, queryFacets, type DirectoryFacets, type DirectoryFilters, type DirectoryPage } from './directory-query'
import { headlinesByEvent } from './headline-prices'
import { gradePriceFrom, type Grade } from './grade-pricing'
import { queryDirectoryFixture, queryFacetsFixture, FIXTURE_EVENTS } from './__fixtures__/directory'

/**
 * Fixture data may be served only outside production, or in production when
 * NEXT_PUBLIC_DIRECTORY_FIXTURE is explicitly set ("1"/"true"). Read lazily so
 * tests can stub the env.
 */
export function fixtureFlagOn(): boolean {
  const flag = (process.env.NEXT_PUBLIC_DIRECTORY_FIXTURE ?? '').trim().toLowerCase()
  return flag === '1' || flag === 'true'
}

export function fixtureAllowed(): boolean {
  return process.env.NODE_ENV !== 'production' || fixtureFlagOn()
}

/** Log the real error server-side; return only an opaque body for anonymous callers. */
export function publicDirectoryError(err: unknown): { body: { error: 'directory_unavailable' }; status: 500 } {
  console.error('[api/directory]', err)
  return { body: { error: 'directory_unavailable' }, status: 500 }
}

export function wantsFixture(searchParams: URLSearchParams): boolean {
  if (!fixtureAllowed()) return false
  return searchParams.get('fixture') === '1' || fixtureFlagOn()
}

export function emptyDirectory(filters: Partial<DirectoryFilters>, wantFacets: boolean) {
  const pageSize = filters.pageSize && filters.pageSize > 0 ? filters.pageSize : DEFAULT_FILTERS.pageSize
  const page = filters.page && filters.page > 0 ? filters.page : 1
  const facets: DirectoryFacets | null = wantFacets
    ? { format: {}, type: {}, region: {}, society: {}, cpd: {}, scope: {}, countryName: {}, band: {}, nonClinical: 0, earlyBirdSoon: null, societiesLive: null, specialty: {} }
    : null
  return { page: { rows: [], total: 0, page, pageSize } as DirectoryPage, facets, usedFixture: false }
}

/** PostgREST's default row cap; a result this long may have been cut off mid-event. */
const TIER_ROW_CAP = 1000

/**
 * Brief F headline prices: ONE extra authenticated query for the tiers of the events on this page, then
 * `headline` set on each row that maps cleanly. Never throws and never blocks the directory: any error
 * (column or table problem, network) leaves the rows without a summary.
 *
 * UX Brief E §2: the same tier rows (no second query) also give `gradePrice` — "from £X for <grade>" — when the
 * signed-in user's grade is known (`opts.grade`, a value or the pending profile read) and the event has a confident
 * match. A grade read that fails is simply no grade.
 */
export async function attachHeadlines(
  supabase: SupabaseClient,
  page: DirectoryPage,
  opts: { grade?: Grade | null | Promise<Grade | null> } = {},
): Promise<DirectoryPage> {
  const rows = page.rows.filter((r) => r.scheduleType !== 'local_centres')
  const ids = [...new Set(rows.map((r) => r.id))]
  if (ids.length === 0) return page
  try {
    const gradeP = Promise.resolve(opts.grade ?? null).catch(() => null)
    const { data, error } = await supabase
      .from('pricing_tiers')
      .select('conference_id, session_id, tier_label, price_gbp, currency, is_early_bird, early_bird_deadline')
      .in('conference_id', ids)
      .order('conference_id', { ascending: true })
      .order('id', { ascending: true })
      .range(0, TIER_ROW_CAP - 1)
    if (error || !Array.isArray(data)) return page
    const tierRows = data as Parameters<typeof headlinesByEvent>[0]
    // Hit the cap: the last event's tiers may be incomplete, and a partial set must never give a summary.
    const truncated = tierRows.length >= TIER_ROW_CAP ? tierRows[tierRows.length - 1].conference_id : null
    const byEvent = headlinesByEvent(tierRows, { truncatedConferenceId: truncated })
    // Kinetic D2: the row count per event, from these same rows (display only). The query is ordered by conference_id
    // ascending, so when it hit the cap only the ids BEFORE the truncated one are complete: they get a count (0 = no
    // tiers stored). The truncated id and every id after it (whose tiers may all have been cut off) stay unknown.
    const tierCountByEvent = new Map<number, number>(
      ids.filter((id) => truncated === null || id < truncated).map((id) => [id, 0])
    )
    for (const t of tierRows) {
      const n = tierCountByEvent.get(t.conference_id)
      if (n !== undefined) tierCountByEvent.set(t.conference_id, n + 1)
    }
    const grade = await gradeP
    const gradeByEvent = new Map<number, NonNullable<ReturnType<typeof gradePriceFrom>>>()
    if (grade && grade !== 'Other') {
      const tiersByEvent = new Map<number, (typeof tierRows)[number][]>()
      for (const t of tierRows) {
        if (t.conference_id === truncated) continue // a partial set must never give a grade price either
        const list = tiersByEvent.get(t.conference_id)
        if (list) list.push(t)
        else tiersByEvent.set(t.conference_id, [t])
      }
      const rowById = new Map(page.rows.map((r) => [r.id, r]))
      for (const [id, tiers] of tiersByEvent) {
        const gp = gradePriceFrom(grade, tiers)
        if (!gp) continue
        // "approx. £" for a non-GBP grade price (E2-FX1 L1): the view's own pound value of the event's lowest fee gives
        // the rate — only when every tier of the event is in the grade price's currency (the view's minimum is then the
        // same money) and both minimums are positive.
        const row = rowById.get(id)
        if (
          row && gp.currency !== 'GBP' && gp.min > 0 && !gp.membersOnly && row.currency?.toUpperCase() === gp.currency &&
          typeof row.priceMin === 'number' && row.priceMin > 0 && typeof row.priceFromGbp === 'number' && row.priceFromGbp > 0 &&
          tiers.every((t) => (t.currency ?? '').trim().toUpperCase() === gp.currency)
        ) {
          gp.approxGbp = (gp.min * row.priceFromGbp) / row.priceMin
        }
        gradeByEvent.set(id, gp)
      }
    }
    return {
      ...page,
      rows: page.rows.map((r) => {
        const headline = byEvent.get(r.id)
        const gradePrice = gradeByEvent.get(r.id)
        const tierCount = tierCountByEvent.get(r.id)
        if (!headline && !gradePrice && tierCount === undefined) return r
        return { ...r, ...(headline ? { headline } : {}), ...(gradePrice ? { gradePrice } : {}), ...(tierCount !== undefined ? { tierCount } : {}) }
      }),
    }
  } catch (err) {
    console.warn('[directory-source] headline prices unavailable', err instanceof Error ? err.message : err)
    return page
  }
}

export async function resolveDirectory(
  supabase: SupabaseClient,
  filters: Partial<DirectoryFilters>,
  opts: { fixture: boolean; wantFacets: boolean; withHeadlines?: boolean; grade?: Grade | null | Promise<Grade | null> }
): Promise<{ page: DirectoryPage; facets: DirectoryFacets | null; usedFixture: boolean }> {
  if (opts.fixture) {
    return {
      page: queryDirectoryFixture(filters),
      facets: opts.wantFacets ? queryFacetsFixture(filters) : null,
      usedFixture: true,
    }
  }

  try {
    const [page, facets] = await Promise.all([
      queryDirectory(supabase, filters),
      opts.wantFacets ? queryFacets(supabase, filters) : Promise.resolve(null),
    ])
    return { page: opts.withHeadlines ? await attachHeadlines(supabase, page, { grade: opts.grade }) : page, facets, usedFixture: false }
  } catch (err) {
    // The migration may not be applied yet in this environment (PGRST205
    // "directory_events not found") — degrade to the fixture rather than
    // hard-failing the whole page, so the UI stays reviewable. Once the
    // migration is confirmed live, an error here is a real bug and should
    // propagate; that's a sign this fallback can be deleted.
    const message = err instanceof Error ? err.message : String(err)
    if (/directory_events|directory_facets|PGRST205|schema cache/i.test(message)) {
      if (!fixtureAllowed()) {
        console.error('directory_events unavailable', message)
        return emptyDirectory(filters, opts.wantFacets)
      }
      console.warn('[directory-source] directory_events not available yet, falling back to fixture:', message)
      return {
        page: queryDirectoryFixture(filters),
        facets: opts.wantFacets ? queryFacetsFixture(filters) : null,
        usedFixture: true,
      }
    }
    throw err
  }
}

/**
 * Soonest upcoming start_date per society short code — used by
 * app/societies/page.tsx's "next event" line. Not something queryDirectory/
 * queryFacets expose (they aggregate counts, not a per-group min), so this
 * does its own narrow query/scan rather than extending either of those.
 */
export async function getSocietyNextDates(
  supabase: SupabaseClient,
  opts: { fixture: boolean }
): Promise<Record<string, string>> {
  const today = new Date().toISOString().slice(0, 10)

  if (opts.fixture) {
    return reduceToEarliest(FIXTURE_EVENTS.filter((e) => e.startDate && e.startDate >= today).map((e) => ({ society: e.society, start_date: e.startDate! })))
  }

  try {
    const { data, error } = await supabase
      .from('directory_events')
      .select('society, start_date')
      .gte('start_date', today)
      .not('society', 'is', null)
      .order('start_date', { ascending: true })
      .limit(2000)
    if (error) throw error
    return reduceToEarliest((data ?? []) as { society: string | null; start_date: string }[])
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err)
    if (/directory_events|PGRST205|schema cache/i.test(message)) {
      if (!fixtureAllowed()) {
        console.error('directory_events unavailable', message)
        return {}
      }
      return reduceToEarliest(FIXTURE_EVENTS.filter((e) => e.startDate && e.startDate >= today).map((e) => ({ society: e.society, start_date: e.startDate! })))
    }
    throw err
  }
}

function reduceToEarliest(rows: { society: string | null; start_date: string }[]): Record<string, string> {
  const out: Record<string, string> = {}
  for (const r of rows) {
    if (!r.society) continue
    if (!out[r.society] || r.start_date < out[r.society]) out[r.society] = r.start_date
  }
  return out
}

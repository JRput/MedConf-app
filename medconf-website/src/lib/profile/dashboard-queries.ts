// Dashboard feed queries (brief 2.5). Pure construction so a test can record the calls.
// The non-clinical filter is added ONLY when it applies: never pass `undefined` to .eq(), postgrest-js serialises it
// as `is_non_clinical=eq.undefined` and Postgres answers 22P02.
import { shouldHideNonClinical } from './non-clinical'

// postgrest-js builder chains trip TypeScript's instantiation-depth limit when typed precisely; the test records calls instead.
/* eslint-disable @typescript-eslint/no-explicit-any */
type Builder = any

export interface DashboardFeedParams {
  specialtySlug: string
  rawSpecialties: string[]
  today: string
  in30: string
  sevenDaysAgo: string
}

export function buildDashboardFeedQueries(
  client: { from: (table: string) => any },
  p: DashboardFeedParams,
): { deadlines: PromiseLike<any>; newInSpecialty: PromiseLike<any> } {
  const hide = shouldHideNonClinical(p.specialtySlug)
  const base = (): Builder => {
    let q: Builder = client.from('directory_events').select('*')
    if (hide) q = q.eq('is_non_clinical', false)
    return q.in('specialty', p.rawSpecialties)
  }
  const deadlines = base()
    .not('abstract_deadline', 'is', null)
    .gte('abstract_deadline', p.today)
    .lte('abstract_deadline', p.in30)
    .order('abstract_deadline', { ascending: true })
    .limit(5)
  const newInSpecialty = base()
    .gte('created_at', p.sevenDaysAgo)
    .order('created_at', { ascending: false })
    .limit(5)
  return { deadlines, newInSpecialty }
}

export const EARLY_BIRD_MAX = 5

export interface EarlyBirdParams {
  specialtySlug: string | null
  rawSpecialties: string[]
  /** Ids the user has saved. Empty array means the saved query is not built. */
  savedIds: number[]
  today: string
  /** today + 14 days, inclusive. */
  in14: string
}

/**
 * "Early-bird prices ending soon" (UX Brief B section 4): events whose next early-bird date falls in the next 14 days.
 * Saved events are asked for separately from the user's specialty so the page can put them first.
 * A query is null when it cannot match anything (no saved ids, no specialty).
 */
export function buildEarlyBirdSoonQueries(
  client: { from: (table: string) => any },
  p: EarlyBirdParams,
): { saved: PromiseLike<any> | null; specialty: PromiseLike<any> | null } {
  const hide = shouldHideNonClinical(p.specialtySlug)
  const base = (): Builder => {
    let q: Builder = client.from('directory_events').select('*')
    if (hide) q = q.eq('is_non_clinical', false)
    return q
      .gte('next_early_bird_deadline', p.today)
      .lte('next_early_bird_deadline', p.in14)
  }
  const saved = p.savedIds.length
    ? base().in('id', p.savedIds).order('next_early_bird_deadline', { ascending: true }).limit(EARLY_BIRD_MAX)
    : null
  // Ask for extra specialty rows: some may duplicate saved ones and are dropped when merging.
  const specialty = p.specialtySlug && p.rawSpecialties.length
    ? base().in('specialty', p.rawSpecialties).order('next_early_bird_deadline', { ascending: true }).limit(EARLY_BIRD_MAX * 2)
    : null
  return { saved, specialty }
}

/** Saved events first, then the specialty's, no duplicates, each group already soonest-first, at most `max`. */
export function mergeEarlyBird<T extends { id: number }>(saved: T[], specialty: T[], max = EARLY_BIRD_MAX): T[] {
  const seen = new Set<number>()
  const out: T[] = []
  for (const row of [...saved, ...specialty]) {
    if (seen.has(row.id)) continue
    seen.add(row.id)
    out.push(row)
    if (out.length >= max) break
  }
  return out
}

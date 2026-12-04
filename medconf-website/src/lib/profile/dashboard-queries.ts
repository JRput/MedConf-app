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

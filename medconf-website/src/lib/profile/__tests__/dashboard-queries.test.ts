import { describe, it, expect } from 'vitest'
import { buildDashboardFeedQueries } from '../dashboard-queries'

function fakeClient() {
  const calls: Array<[string, unknown[]]> = []
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const chain: any = new Proxy({}, {
    get(_t, prop: string) {
      if (prop === 'then') return undefined
      return (...args: unknown[]) => { calls.push([prop, args]); return chain }
    },
  })
  return { calls, client: { from: (t: string) => { calls.push(['from', [t]]); return chain } } }
}
const params = { rawSpecialties: ['Cardiology'], today: '2026-12-04', in30: '2027-01-03', sevenDaysAgo: '2026-11-27T00:00:00Z' }

describe('buildDashboardFeedQueries', () => {
  it('filters out non-clinical rows for a clinical specialty', () => {
    const { calls, client } = fakeClient()
    buildDashboardFeedQueries(client, { ...params, specialtySlug: 'cardiology' })
    const nc = calls.filter(([m, a]) => m === 'eq' && a[0] === 'is_non_clinical')
    expect(nc).toHaveLength(2)
    expect(nc.every(([, a]) => a[1] === false)).toBe(true)
  })
  it('makes no is_non_clinical call for leadership-management', () => {
    const { calls, client } = fakeClient()
    buildDashboardFeedQueries(client, { ...params, specialtySlug: 'leadership-management' })
    expect(JSON.stringify(calls)).not.toContain('is_non_clinical')
    expect(calls.filter(([m]) => m === 'from')).toHaveLength(2)
  })
  it('never passes undefined to eq', () => {
    const { calls, client } = fakeClient()
    buildDashboardFeedQueries(client, { ...params, specialtySlug: 'leadership-management' })
    expect(calls.filter(([m]) => m === 'eq')).toHaveLength(0)
  })
})

import { buildEarlyBirdSoonQueries, mergeEarlyBird } from '../dashboard-queries'

const ebParams = { specialtySlug: 'cardiology', rawSpecialties: ['Cardiology'], savedIds: [3, 9], today: '2026-12-04', in14: '2026-12-18' }

describe('buildEarlyBirdSoonQueries', () => {
  it('builds a saved query ordered soonest-first, limited to five, inside the 14-day window', () => {
    const { calls, client } = fakeClient()
    const { saved } = buildEarlyBirdSoonQueries(client, ebParams)
    expect(saved).not.toBeNull()
    expect(calls).toContainEqual(['gte', ['next_early_bird_deadline', '2026-12-04']])
    expect(calls).toContainEqual(['lte', ['next_early_bird_deadline', '2026-12-18']])
    expect(calls).toContainEqual(['in', ['id', [3, 9]]])
    expect(calls).toContainEqual(['order', ['next_early_bird_deadline', { ascending: true }]])
    expect(calls).toContainEqual(['limit', [5]])
  })
  it('asks for extra specialty rows so duplicates of saved ones can be dropped', () => {
    const { calls, client } = fakeClient()
    buildEarlyBirdSoonQueries(client, ebParams)
    expect(calls).toContainEqual(['in', ['specialty', ['Cardiology']]])
    expect(calls).toContainEqual(['limit', [10]])
  })
  it('hides non-clinical rows on both queries for a clinical specialty', () => {
    const { calls, client } = fakeClient()
    buildEarlyBirdSoonQueries(client, ebParams)
    expect(calls.filter(([m, a]) => m === 'eq' && a[0] === 'is_non_clinical' && a[1] === false)).toHaveLength(2)
  })
  it('makes no is_non_clinical call for leadership-management, and never passes undefined', () => {
    const { calls, client } = fakeClient()
    buildEarlyBirdSoonQueries(client, { ...ebParams, specialtySlug: 'leadership-management' })
    expect(JSON.stringify(calls)).not.toContain('is_non_clinical')
    expect(calls.filter(([m]) => m === 'eq')).toHaveLength(0)
  })
  it('skips queries that cannot match: no saved ids, no specialty', () => {
    const { client } = fakeClient()
    const r = buildEarlyBirdSoonQueries(client, { ...ebParams, savedIds: [], specialtySlug: null, rawSpecialties: [] })
    expect(r.saved).toBeNull()
    expect(r.specialty).toBeNull()
  })
})

describe('mergeEarlyBird', () => {
  const row = (id: number) => ({ id })
  it('puts saved first, drops duplicates and caps at five', () => {
    const out = mergeEarlyBird([row(1), row(2)], [row(2), row(3), row(4), row(5), row(6), row(7)])
    expect(out.map((r) => r.id)).toEqual([1, 2, 3, 4, 5])
  })
  it('returns the specialty rows when nothing is saved', () => {
    expect(mergeEarlyBird([], [row(8), row(9)]).map((r) => r.id)).toEqual([8, 9])
  })
  it('returns an empty list for the empty state', () => expect(mergeEarlyBird([], [])).toEqual([]))
})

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

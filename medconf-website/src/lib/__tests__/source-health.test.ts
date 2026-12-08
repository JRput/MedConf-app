import { describe, expect, it } from 'vitest'
import {
  count, days, parseSourceHealth, parseSourceRow, pct, ragCounts, sortSources, sourceEventsHref, sourceHealthErrorMessage, normaliseRag,
} from '../admin/source-health'

const raw = (id: number, over: Record<string, unknown> = {}, payload: Record<string, unknown> = {}) => ({
  source_id: id,
  source_name: `Source ${id}`,
  society: `S${id}`,
  is_active: true,
  run_date: '2026-12-08',
  rag: 'green',
  payload: {
    last_run_status: 'success', live_events: 10, sessions: 0, freshness_median_days: 2, freshness_max_days: 5,
    oldest_unchecked_id: 77, accuracy_pct_7d: 96.5, field_accuracy: { fees: 100, venue: 90 }, open_contradictions: 0,
    coverage: { fees: 80, venue: 70 }, last_structural_alarm: null, desc_good_pct: 88, ai_due: 4, ai_done: 20, ai_deferred: 1,
    ...payload,
  },
  ...over,
})

describe('parseSourceRow', () => {
  it('maps a full row', () => {
    const r = parseSourceRow(raw(7))!
    expect(r).toMatchObject({
      sourceId: 7, name: 'Source 7', society: 'S7', isActive: true, rag: 'green', lastRunStatus: 'success', liveEvents: 10,
      freshnessMedianDays: 2, freshnessMaxDays: 5, oldestUncheckedId: 77, accuracyPct7d: 96.5, openContradictions: 0,
      descGoodPct: 88, aiDue: 4, aiDone: 20, aiDeferred: 1, coveragePct: null,
    })
    expect(r.fieldAccuracy).toEqual({ fees: 100, venue: 90 })
    expect(r.coverage).toEqual({ fees: 80, venue: 70 })
  })
  it('survives a missing / malformed payload and odd types', () => {
    const r = parseSourceRow({ source_id: '9', rag: 'purple', payload: null })!
    expect(r).toMatchObject({ sourceId: 9, name: 'Source 9', rag: 'grey', liveEvents: null, accuracyPct7d: null, fieldAccuracy: {} })
    expect(parseSourceRow({ source_name: 'no id' })).toBeNull()
    expect(parseSourceRow(null)).toBeNull()
    expect(parseSourceRow(raw(1, {}, { live_events: '12', coverage: 83.2, last_structural_alarm: { at: '2026-12-01', text: 'layout changed' } }))).toMatchObject({
      liveEvents: 12, coveragePct: 83.2, coverage: {}, lastStructuralAlarm: '2026-12-01 · layout changed',
    })
  })
  it('normalises rag', () => {
    expect(normaliseRag('RED')).toBe('red')
    expect(normaliseRag('yellow')).toBe('amber')
    expect(normaliseRag(null)).toBe('grey')
  })
})

describe('parseSourceHealth', () => {
  it('keeps the latest run per source and ignores non-arrays', () => {
    const rows = parseSourceHealth([raw(1, { run_date: '2026-12-06', rag: 'red' }), raw(1, { run_date: '2026-12-08', rag: 'green' }), raw(2)])
    expect(rows.map((r) => [r.sourceId, r.rag])).toEqual([[1, 'green'], [2, 'green']])
    expect(parseSourceHealth(null)).toEqual([])
    expect(parseSourceHealth({})).toEqual([])
  })
})

describe('sortSources', () => {
  const rows = parseSourceHealth([
    raw(1, { rag: 'green', source_name: 'Bravo' }, { accuracy_pct_7d: 99, freshness_max_days: 3 }),
    raw(2, { rag: 'red', source_name: 'Alpha' }, { accuracy_pct_7d: 40, freshness_max_days: 30 }),
    raw(3, { rag: 'amber', source_name: 'Charlie' }, { accuracy_pct_7d: null, freshness_max_days: null }),
    raw(4, { rag: null, source_name: 'Delta' }, { accuracy_pct_7d: 70, freshness_max_days: 12 }),
  ])
  const ids = (x: typeof rows) => x.map((r) => r.sourceId)
  it('worst health first by default order', () => expect(ids(sortSources(rows, 'rag', 'asc'))).toEqual([2, 3, 1, 4]))
  it('by name', () => expect(ids(sortSources(rows, 'name', 'asc'))).toEqual([2, 1, 3, 4]))
  it('missing values go last in both directions', () => {
    expect(ids(sortSources(rows, 'accuracy', 'asc'))).toEqual([2, 4, 1, 3])
    expect(ids(sortSources(rows, 'accuracy', 'desc'))).toEqual([1, 4, 2, 3])
    expect(ids(sortSources(rows, 'freshness', 'desc'))).toEqual([2, 4, 1, 3])
  })
  it('does not mutate its input', () => {
    const before = ids(rows)
    sortSources(rows, 'name', 'desc')
    expect(ids(rows)).toEqual(before)
  })
  it('counts', () => expect(ragCounts(rows)).toEqual({ red: 1, amber: 1, green: 1, grey: 1 }))
})

describe('helpers', () => {
  it('links to the directory by society', () => {
    expect(sourceEventsHref({ society: 'RCGP' })).toBe('/conferences?society=RCGP')
    expect(sourceEventsHref({ society: 'Vascular Society' })).toBe('/conferences?society=Vascular%20Society')
    expect(sourceEventsHref({ society: null })).toBeNull()
  })
  it('formats', () => {
    expect(pct(96.54)).toBe('96.5%')
    expect(pct(100)).toBe('100%')
    expect(pct(null)).toBe('—')
    expect(days(4.6)).toBe('5 d')
    expect(count(12345)).toBe('12,345')
    expect(count(null)).toBe('—')
  })
  it('maps rpc errors to friendly text (never the raw message)', () => {
    expect(sourceHealthErrorMessage({ code: 'PGRST202', message: 'Could not find the function public.admin_source_health' })).toMatch(/not available yet/)
    expect(sourceHealthErrorMessage({ code: '42501', message: 'permission denied for function admin_source_health' })).toMatch(/not allowed/)
    const other = sourceHealthErrorMessage({ message: 'select * from secret_table failed' })
    expect(other).toMatch(/could not be loaded/)
    expect(other).not.toMatch(/secret_table/)
  })
})

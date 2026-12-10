import { describe, expect, it } from 'vitest'
import {
  count, days, flagSince, flagsText, parseSourceHealth, parseSourceRow, pct, ragCounts, sortSources, sourceEventsHref, sourceHealthErrorMessage, normaliseRag,
} from '../admin/source-health'

// The payload shape of source_health_report.build_payloads (see lib/admin/source-health.ts); fixture.test.tsx proves it against the
// real Python output.
const raw = (id: number, over: Record<string, unknown> = {}, payload: Record<string, unknown> = {}) => ({
  source_id: id,
  source_name: `Source ${id}`,
  society: `S${id}`,
  is_active: true,
  run_date: '2026-12-08',
  rag: 'green',
  payload: {
    last_run: { status: 'success', at: '2026-12-08T01:00:00+00:00', found: 10, errors: 0, detail: '' },
    live_events: 10, sessions: 0, future_sessions: 0,
    freshness: { median: 2, max: 5, stale_n: 0, oldest_id: 77, n: 10 },
    accuracy: { accuracy: 96.5, decisive: 40, reports: 3, fields: { fees: { accuracy: 100, decisive: 20 }, venue: { accuracy: 90, decisive: 20 } } },
    contradictions: { open: 0, by_code: {}, stale_detail: 0 },
    coverage: { fees_pct: 80, abstracts_pct: null, venue_pct: 70, city_pct: 60, country_pct: 50 },
    shape: { last_run_at: '2026-12-08T01:00:00+00:00', last_alarm: null, alarm_recent: false },
    ai: { due: 4, done: 20, deferred: 1 },
    descriptions: { good_pct: 88, n_checked: 10, n_ok: 9, previous_good_pct: null },
    flags: { open: 4, over_7d: 2, examples: [{ conference_id: 12, field: 'tiers', reason_code: 'stored_tiers_kept_unconfirmed', first_flagged_on: '2026-11-30' }], note: null },
    rag: 'green', rag_reasons: [],
    ...payload,
  },
  ...over,
})

describe('flags (ticket OR-TD)', () => {
  it('parses open / over-7-day counts and examples', () => {
    expect(parseSourceRow(raw(7))).toMatchObject({
      flagsOpen: 4, flagsOver7d: 2, flagsNote: null,
      flagExamples: [{ conferenceId: 12, field: 'tiers', reasonCode: 'stored_tiers_kept_unconfirmed', since: '2026-11-30' }],
    })
  })
  it('an older payload without flags parses to nulls and an empty list', () => {
    const r = parseSourceRow(raw(7, {}, { flags: undefined }))!
    expect(r).toMatchObject({ flagsOpen: null, flagsOver7d: null, flagExamples: [], flagsNote: null })
    expect(flagsText(r)).toBe('—')
  })
  it('drops malformed examples, keeps the table-missing note, tolerates wrong types', () => {
    const r = parseSourceRow(raw(7, {}, { flags: { open: '3', over_7d: 0, note: 'contract_flags table missing', examples: [{ conference_id: 'x', field: 'a' }, { conference_id: 5 }, null, { conference_id: '9', field: 'city', first_flagged_on: '2026-12-01T10:00:00Z' }] } }))!
    expect(r.flagsOpen).toBe(3)
    expect(r.flagsNote).toBe('contract_flags table missing')
    expect(r.flagExamples).toEqual([{ conferenceId: 9, field: 'city', reasonCode: null, since: '2026-12-01' }])
    expect(parseSourceRow(raw(7, {}, { flags: 'nope' }))).toMatchObject({ flagsOpen: null, flagExamples: [] })
  })
  it('formats the counts and the since date', () => {
    expect(flagsText({ flagsOpen: 5, flagsOver7d: 2 })).toBe('2 / 5')
    expect(flagsText({ flagsOpen: 0, flagsOver7d: 0 })).toBe('0 / 0')
    expect(flagSince('2026-11-25')).toBe('25 Nov 2026')
    expect(flagSince(null)).toBe('date unknown')
    expect(flagSince('soon')).toBe('soon')
  })
  it('sorts by values flagged 7+ days, most first, rows without data last', () => {
    const rows = [1, 2, 3].map((id) => parseSourceRow(raw(id, {}, { flags: id === 3 ? undefined : { open: id, over_7d: id, examples: [], note: null } }))!)
    expect(sortSources(rows, 'flags', 'desc').map((r) => r.sourceId)).toEqual([2, 1, 3])
    expect(sortSources(rows, 'flags', 'asc').map((r) => r.sourceId)).toEqual([1, 2, 3])
  })
})

describe('parseSourceRow', () => {
  it('maps a full row', () => {
    const r = parseSourceRow(raw(7))!
    expect(r).toMatchObject({
      sourceId: 7, name: 'Source 7', society: 'S7', isActive: true, rag: 'green', lastRunStatus: 'success', liveEvents: 10,
      freshnessMedianDays: 2, freshnessMaxDays: 5, oldestUncheckedId: 77, accuracyPct7d: 96.5, openContradictions: 0,
      descGoodPct: 88, aiDue: 4, aiDone: 20, aiDeferred: 1,
    })
    expect(r.fieldAccuracy).toEqual({ fees: 100, venue: 90 })
    expect(r.coverage).toEqual({ fees_pct: 80, venue_pct: 70, city_pct: 60, country_pct: 50 })
  })
  it('survives a missing / malformed payload and odd types', () => {
    const r = parseSourceRow({ source_id: '9', rag: 'purple', payload: null })!
    expect(r).toMatchObject({ sourceId: 9, name: 'Source 9', rag: 'grey', liveEvents: null, accuracyPct7d: null, fieldAccuracy: {} })
    expect(parseSourceRow({ source_name: 'no id' })).toBeNull()
    expect(parseSourceRow(null)).toBeNull()
    expect(parseSourceRow(raw(1, {}, { live_events: '12', coverage: 83.2, shape: { last_alarm: { at: '2026-12-01T01:00:00+00:00', alarms: ['sessions_zero:120', 'x'] } } }))).toMatchObject({
      liveEvents: 12, coverage: {}, lastStructuralAlarm: '2026-12-01 · sessions_zero:120; x',
    })
    // a source with no health row yet (payload null) and a payload with null sections
    expect(parseSourceRow({ source_id: 5, source_name: 'New', rag: null, payload: null })).toMatchObject({ rag: 'grey', freshnessMaxDays: null, accuracyPct7d: null, aiDue: null, lastStructuralAlarm: null })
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
    raw(1, { rag: 'green', source_name: 'Bravo' }, { accuracy: { accuracy: 99 }, freshness: { max: 3 } }),
    raw(2, { rag: 'red', source_name: 'Alpha' }, { accuracy: { accuracy: 40 }, freshness: { max: 30 } }),
    raw(3, { rag: 'amber', source_name: 'Charlie' }, { accuracy: { accuracy: null }, freshness: null }),
    raw(4, { rag: null, source_name: 'Delta' }, { accuracy: { accuracy: 70 }, freshness: { max: 12 } }),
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

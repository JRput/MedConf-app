import { describe, expect, it } from 'vitest'
import { abstractCheckedDate, checkedOnDate, feesCheckedDate, formatCheckedDate } from '../checked-on'

describe('formatCheckedDate', () => {
  it('formats as d Mon yyyy', () => {
    expect(formatCheckedDate('2026-12-07T01:41:00Z')).toBe('7 Dec 2026')
    expect(formatCheckedDate('2026-09-01')).toBe('1 Sep 2026')
  })
  it('null for absent / garbage', () => {
    expect(formatCheckedDate(null)).toBeNull()
    expect(formatCheckedDate(undefined)).toBeNull()
    expect(formatCheckedDate('not a date')).toBeNull()
  })
})

describe('checkedOnDate', () => {
  const at = '2026-12-07T01:41:00Z'
  it('shows the date after a good read, or when the outcome column is missing', () => {
    expect(checkedOnDate({ last_detail_at: at, last_detail_outcome: 'ok' })).toBe('7 Dec 2026')
    expect(checkedOnDate({ last_detail_at: at, last_detail_outcome: 'unchanged' })).toBe('7 Dec 2026')
    expect(checkedOnDate({ last_detail_at: at })).toBe('7 Dec 2026')
    expect(checkedOnDate({ last_detail_at: at, last_detail_outcome: null })).toBe('7 Dec 2026')
  })
  it.each(['failed', 'blocked', 'error_page'])('hidden when the last read was %s', (o) => {
    expect(checkedOnDate({ last_detail_at: at, last_detail_outcome: o })).toBeNull()
  })
  it('hidden when there is no read date (or the column is absent)', () => {
    expect(checkedOnDate({ last_detail_at: null, last_detail_outcome: 'ok' })).toBeNull()
    expect(checkedOnDate({})).toBeNull()
  })
})

describe('per-field dates', () => {
  it('fees: the latest tier written_at; none when absent or the read failed', () => {
    const c = { last_detail_at: '2026-12-07T01:00:00Z', last_detail_outcome: 'ok' }
    expect(feesCheckedDate(c, [{ written_at: '2026-12-01T10:00:00Z' }, { written_at: '2026-12-05T10:00:00Z' }, { written_at: null }])).toBe('5 Dec 2026')
    expect(feesCheckedDate(c, [{ written_at: null }, {}])).toBeNull()
    expect(feesCheckedDate(c, [])).toBeNull()
    expect(feesCheckedDate({ ...c, last_detail_outcome: 'blocked' }, [{ written_at: '2026-12-05T10:00:00Z' }])).toBeNull()
  })
  it('abstract deadline: field_evidence.abstract_deadline.at', () => {
    const c = { last_detail_at: '2026-12-07T01:00:00Z', last_detail_outcome: 'ok', field_evidence: { abstract_deadline: { at: '2026-12-06T04:00:00Z' } } }
    expect(abstractCheckedDate(c)).toBe('6 Dec 2026')
    expect(abstractCheckedDate({ ...c, field_evidence: null })).toBeNull()
    expect(abstractCheckedDate({ ...c, field_evidence: { abstract_deadline: null } })).toBeNull()
    expect(abstractCheckedDate({ ...c, last_detail_outcome: 'failed' })).toBeNull()
  })
})

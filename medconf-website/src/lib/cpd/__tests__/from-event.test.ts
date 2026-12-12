import { describe, it, expect } from 'vitest'
import {
  snapshotFromConference, canLogAttendance, addAttended, dismissAttendPrompt, attendRows, dashboardLogPrompts, type AttendSource,
} from '../from-event'
import type { DirectoryEvent } from '@/lib/directory'

const conf = (o: Partial<AttendSource> = {}): AttendSource => ({
  id: 7, conference_name: 'Cardiology Update', organiser_name: null, start_date: '2026-11-01', end_date: '2026-11-02',
  venue_name: 'ExCeL', city: 'London', event_format: 'in_person', event_type: 'conference', specialty: 'Cardiology', cpd_points: null, ...o,
})
const ev = (o: Partial<DirectoryEvent> = {}) =>
  ({ id: 1, name: 'E', href: '/conferences/1', startDate: '2026-12-01', endDate: null, isOnDemand: false, ...o }) as DirectoryEvent

describe('snapshotFromConference', () => {
  it('D1: published points are copied, source event, confirmed', () => {
    const s = snapshotFromConference(conf({ cpd_points: 6 }), 'BSGE')
    expect(s).toMatchObject({ cpd_points: 6, points_source: 'event', points_status: 'confirmed', organiser: 'BSGE', location: 'ExCeL, London', event_type: 'conference' })
  })
  it('D2: no points -> needs_input with null points and source', () => {
    for (const p of [null, 0]) {
      expect(snapshotFromConference(conf({ cpd_points: p }))).toMatchObject({ cpd_points: null, points_source: null, points_status: 'needs_input' })
    }
  })
  it('organiser name wins over society; online is "Online"; degree maps to other; bad end date dropped', () => {
    expect(snapshotFromConference(conf({ organiser_name: 'RCOG' }), 'BSGE').organiser).toBe('RCOG')
    expect(snapshotFromConference(conf({ event_format: 'online' })).location).toBe('Online')
    expect(snapshotFromConference(conf({ event_type: 'degree' })).event_type).toBe('other')
    expect(snapshotFromConference(conf({ end_date: '2026-10-01' })).end_date).toBeNull()
  })
})

describe('canLogAttendance (D3)', () => {
  it('false before the start date, true from the start day on', () => {
    expect(canLogAttendance({ start_date: '2026-12-13' }, '2026-12-12')).toBe(false)
    expect(canLogAttendance({ start_date: '2026-12-12' }, '2026-12-12')).toBe(true)
    expect(canLogAttendance({ start_date: '2026-01-01' }, '2026-12-12')).toBe(true)
  })
  it('false when undated or an on-demand recording', () => {
    expect(canLogAttendance({ start_date: null }, '2026-12-12')).toBe(false)
    expect(canLogAttendance({ start_date: '2026-01-01', is_on_demand: true }, '2026-12-12')).toBe(false)
  })
})

function fakeClient(opts: { existing?: unknown; insertError?: { code: string } }) {
  const calls: string[] = []
  const select = (rows: unknown) => ({
    eq: () => ({ maybeSingle: async () => ({ data: rows, error: null }), single: async () => ({ data: rows, error: null }) }),
  })
  return {
    calls,
    from: () => ({
      select: () => select(opts.existing ?? null),
      insert: (v: unknown) => {
        calls.push(JSON.stringify(v))
        return { select: () => ({ single: async () => (opts.insertError ? { data: null, error: opts.insertError } : { data: { id: 'new', ...(v as object) }, error: null }) }), then: undefined }
      },
    }),
  } as never
}

describe('addAttended', () => {
  it('returns the existing entry and inserts nothing', async () => {
    const c = fakeClient({ existing: { id: 'old' } }) as unknown as { calls: string[] }
    const r = await addAttended(c as never, conf())
    expect(r).toMatchObject({ created: false, entry: { id: 'old' } })
    expect(c.calls).toHaveLength(0)
  })
  it('inserts the snapshot when absent', async () => {
    const c = fakeClient({}) as unknown as { calls: string[] }
    const r = await addAttended(c as never, conf({ cpd_points: 3 }))
    expect(r.created).toBe(true)
    expect(c.calls[0]).toContain('"conference_id":7')
  })
  it('refuses an undated event', async () => {
    await expect(addAttended(fakeClient({}), conf({ start_date: null }))).rejects.toThrow()
  })
})

describe('dismissAttendPrompt', () => {
  it('ignores an already-dismissed prompt but surfaces other errors', async () => {
    const mk = (code: string) => ({ from: () => ({ insert: async () => ({ error: { code } }) }) }) as never
    await expect(dismissAttendPrompt(mk('23505'), 1)).resolves.toBeUndefined()
    await expect(dismissAttendPrompt(mk('42501'), 1)).rejects.toBeTruthy()
  })
})

describe('/saved prompt rows', () => {
  const today = '2026-12-12'
  it('past pending, past logged, dismissed hidden, future hidden', () => {
    const events = [ev({ id: 1, startDate: '2026-11-01' }), ev({ id: 2, startDate: '2026-11-02' }), ev({ id: 3, startDate: '2026-11-03' }), ev({ id: 4, startDate: '2027-01-01' })]
    const rows = attendRows(events, new Set([2]), new Set([3]), today)
    expect(rows.map((r) => [r.event.id, r.status])).toEqual([[1, 'pending'], [2, 'logged']])
  })
})

describe('dashboard card filtering', () => {
  const today = '2026-12-12'
  it('keeps events ended within 60 days, excludes logged, dismissed, older, ongoing, future; max 5, newest first', () => {
    const events = [
      ev({ id: 1, startDate: '2026-12-01', endDate: '2026-12-02' }),
      ev({ id: 2, startDate: '2026-10-14', endDate: null }), // exactly 59 days ago: in
      ev({ id: 3, startDate: '2026-10-12', endDate: '2026-10-13' }), // 60 days: boundary in
      ev({ id: 4, startDate: '2026-10-01', endDate: '2026-10-02' }), // too old
      ev({ id: 5, startDate: '2026-12-10', endDate: '2026-12-14' }), // ongoing
      ev({ id: 6, startDate: '2027-02-01' }), // future
      ev({ id: 7, startDate: '2026-11-20' }), // logged
      ev({ id: 8, startDate: '2026-11-21' }), // dismissed
    ]
    const out = dashboardLogPrompts(events, new Set([7]), new Set([8]), today)
    expect(out.map((e) => e.id)).toEqual([1, 2, 3])
    const many = Array.from({ length: 9 }, (_, i) => ev({ id: 100 + i, startDate: `2026-12-0${i + 1}` }))
    expect(dashboardLogPrompts(many, new Set(), new Set(), today)).toHaveLength(5)
  })
})

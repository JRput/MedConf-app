import { describe, it, expect, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import type { SupabaseClient } from '@supabase/supabase-js'
import { snapshotFromSession, showSessionPicker, sessionLabel, addAttended, loggedAndDismissed, fetchAttendableSessions, type AttendSource, type AttendableSession } from '../from-event'
import { isDateRangeViolation, insertEntry, CPD_DATE_RANGE_MESSAGE } from '../entries'
import { AttendedButtonView, showAttendControl } from '@/components/event/AttendedButton'

const course = (o: Partial<AttendSource> = {}): AttendSource => ({
  id: 9, conference_name: 'ILS Course', organiser_name: null, start_date: '2027-02-01', end_date: '2027-02-01', venue_name: 'Parent Hall', city: 'Parentville',
  event_format: 'in_person', event_type: 'course', specialty: 'Emergency Medicine', cpd_points: null, ...o,
})
const sess = (o: Partial<AttendableSession> = {}): AttendableSession => ({
  session_key: 'k1', start_date: '2026-11-12', end_date: '2026-11-13', start_time: '09:00', venue_name: 'Leeds Centre', city: 'Leeds', region: null, country: 'GB', ...o,
})

describe('snapshotFromSession', () => {
  it('takes date and place from the session, the rest from the course', () => {
    const s = snapshotFromSession(course({ cpd_points: 6 }), sess(), 'Resus')
    expect(s).toMatchObject({ conference_id: 9, start_date: '2026-11-12', end_date: '2026-11-13', location: 'Leeds Centre, Leeds', title: 'ILS Course', organiser: 'Resus', event_type: 'course', specialty: 'Emergency Medicine', cpd_points: 6, points_source: 'event', points_status: 'confirmed' })
  })
  it('never uses the parent place; no course points -> needs_input', () => {
    const s = snapshotFromSession(course(), sess({ venue_name: null, city: null, country: null }))
    expect(s.location).toBeNull()
    expect(s).toMatchObject({ cpd_points: null, points_status: 'needs_input' })
  })
  it('online course reads Online', () => {
    expect(snapshotFromSession(course({ event_format: 'online' }), sess()).location).toBe('Online')
  })
})

describe('picker visibility', () => {
  it('only signed in, course, with sessions', () => {
    expect(showSessionPicker(true, 'course', [sess()])).toBe(true)
    expect(showSessionPicker(true, 'course', [])).toBe(false)
    expect(showSessionPicker(true, 'conference', [sess()])).toBe(false)
    expect(showSessionPicker(false, 'course', [sess()])).toBe(false)
  })
  it('control: a future-start course is offered when signed in; a future conference is not; signed out never', () => {
    expect(showAttendControl({ start_date: '2027-02-01', event_type: 'course' }, '2026-12-13', true)).toBe(true)
    expect(showAttendControl({ start_date: '2027-02-01', event_type: 'conference' }, '2026-12-13', true)).toBe(false)
    expect(showAttendControl({ start_date: '2027-02-01', event_type: 'course' }, '2026-12-13', false)).toBe(false)
  })
  it('view renders the picker with labels, or the plain button without sessions, or the logged state', () => {
    const html = renderToStaticMarkup(<AttendedButtonView state="idle" sessions={[sess(), sess({ session_key: 'k2', start_date: '2026-10-01', start_time: null })]} />)
    expect(html).toContain('data-testid="session-picker"')
    expect(html).toContain('12 Nov 2026 · 09:00 · Leeds Centre, Leeds')
    expect(html).toContain('1 Oct 2026')
    expect(renderToStaticMarkup(<AttendedButtonView state="idle" sessions={[]} />)).toContain('data-testid="attended-button"')
    const logged = renderToStaticMarkup(<AttendedButtonView state="logged" sessions={[sess()]} />)
    expect(logged).toContain('In your CPD log')
    expect(logged).not.toContain('session-picker')
  })
  it('label drops duplicate venue/city', () => {
    expect(sessionLabel(sess({ venue_name: 'Leeds', city: 'leeds', start_time: null }))).toBe('12 Nov 2026 · Leeds')
  })
})

// A fake client with a 1000-row cap that records inserts.
function fakeDb(opts: { entries?: number[]; dismissals?: number[]; existing?: unknown; insertError?: { code: string; message?: string } }) {
  const inserts: unknown[] = []
  const table = (ids: number[]) => ({
    select: () => {
      const q = {
        not: () => q,
        order: () => q,
        range: (a: number, b: number) => Promise.resolve({ data: ids.slice(a, Math.min(b + 1, a + 1000)).map((conference_id) => ({ conference_id })), error: null }),
      }
      return q
    },
  })
  const db = {
    from: (t: string) => {
      if (t === 'cpd_entries')
        return {
          ...table(opts.entries ?? []),
          select: (cols?: string) => {
            if (cols === '*') return { eq: () => ({ maybeSingle: () => Promise.resolve({ data: opts.existing ?? null, error: null }), single: () => Promise.resolve({ data: opts.existing, error: null }) }) }
            return table(opts.entries ?? []).select()
          },
          insert: (row: unknown) => {
            inserts.push(row)
            return { select: () => ({ single: () => Promise.resolve(opts.insertError ? { data: null, error: opts.insertError } : { data: { id: 'x', ...(row as object) }, error: null }) }) }
          },
        }
      return table(opts.dismissals ?? [])
    },
  }
  return { db: db as unknown as SupabaseClient, inserts }
}

describe('paging and writes', () => {
  it('loggedAndDismissed reads past the 1000-row cap', async () => {
    const entries = Array.from({ length: 2300 }, (_, i) => i + 1)
    const dismissals = Array.from({ length: 1000 }, (_, i) => 5000 + i)
    const { db } = fakeDb({ entries, dismissals })
    const r = await loggedAndDismissed(db)
    expect(r.logged.size).toBe(2300)
    expect(r.dismissed.size).toBe(1000)
  })
  it('addAttended with a session inserts that session; an existing entry is returned, no second one', async () => {
    const a = fakeDb({})
    const r = await addAttended(a.db, course({ cpd_points: 3 }), 'Resus', sess())
    expect(r.created).toBe(true)
    expect(a.inserts[0]).toMatchObject({ conference_id: 9, start_date: '2026-11-12', location: 'Leeds Centre, Leeds', cpd_points: 3 })
    const b = fakeDb({ existing: { id: 'old', conference_id: 9 } })
    const r2 = await addAttended(b.db, course(), null, sess())
    expect(r2.created).toBe(false)
    expect(b.inserts).toHaveLength(0)
  })
  it('23514 maps to the friendly message', async () => {
    const err = { code: '23514', message: 'new row violates check constraint "cpd_entries_start_date_range_check"' }
    expect(isDateRangeViolation(err)).toBe(true)
    expect(isDateRangeViolation({ code: '23514', message: 'violates check constraint "other_check"' })).toBe(false)
    expect(isDateRangeViolation({ code: '23505' })).toBe(false)
    const { db } = fakeDb({ insertError: err })
    await expect(addAttended(db, course(), null, sess())).rejects.toThrow(CPD_DATE_RANGE_MESSAGE)
    expect(await insertEntry(db as never, {} as never)).toEqual({ ok: false, reason: 'date_range' })
  })
  it('fetchAttendableSessions throws on rpc error and filters bad rows', async () => {
    const ok = { rpc: vi.fn().mockResolvedValue({ data: [sess(), { session_key: 1 }], error: null }) }
    expect(await fetchAttendableSessions(ok, 9)).toHaveLength(1)
    await expect(fetchAttendableSessions({ rpc: vi.fn().mockResolvedValue({ data: null, error: new Error('x') }) }, 9)).rejects.toThrow()
  })
})

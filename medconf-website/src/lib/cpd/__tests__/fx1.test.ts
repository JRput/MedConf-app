// D-FX1 (blind review of Brief D): regression tests for B1, B2, L1 and L2.
import { describe, it, expect } from 'vitest'
import {
  addAttended, attendRows, attendableFromRow, dashboardLogPrompts, fetchAttendable, snapshotFromConference, sourceFromAttendable,
  type AttendableRow,
} from '../from-event'
import { buildEditPatch, fetchEntries, formFromEntry, pointsPatch, validateCpdForm, emptyForm } from '../entries'
import { listPeriods } from '../period'
import { openPanelState } from '@/components/cpd/EntryCard'
import type { CpdEntry } from '../types'

const TODAY = '2026-12-12'

const row = (o: Partial<AttendableRow> = {}): AttendableRow => ({
  id: 41, conference_name: 'BCIS Advanced Cardiovascular Intervention', start_date: '2026-11-20', end_date: '2026-11-21',
  venue_name: 'Manchester Central', city: 'Manchester', country: 'United Kingdom', event_format: 'in_person', event_type: 'conference',
  specialty: 'Cardiology', cpd_points: 12, organiser_name: null, society: 'BCIS', archived: true, ...o,
})

function entry(over: Partial<CpdEntry> = {}): CpdEntry {
  return {
    id: 'e1', user_id: 'u1', conference_id: 9, title: 'Teaching day', organiser: null, start_date: '2026-11-02', end_date: null,
    location: null, format: null, event_type: 'course', specialty: null, cpd_points: null, points_source: null, points_status: 'needs_input',
    cpd_category: null, reflection: null, certificate_note: null, created_at: '', updated_at: '', ...over,
  }
}

// ---- B1: the prompts read the caller's started saved events, archived ones included -------------------------------

describe('B1 my_attendable_events', () => {
  it('calls the RPC with the 365-day window and maps rows; an archived event has no page link', async () => {
    const calls: unknown[] = []
    const client = { rpc: async (fn: string, args: unknown) => { calls.push([fn, args]); return { data: [row(), row({ id: 42, archived: false })], error: null } } }
    const list = await fetchAttendable(client)
    expect(calls).toEqual([['my_attendable_events', { p_days: 365 }]])
    expect(list.map((e) => [e.id, e.href])).toEqual([[41, null], [42, '/conferences/42']])
    expect(list[0]).toMatchObject({ name: 'BCIS Advanced Cardiovascular Intervention', startDate: '2026-11-20', endDate: '2026-11-21', isOnDemand: false })
  })

  it('throws on an RPC error (the prompts hide instead of claiming there is nothing)', async () => {
    const client = { rpc: async () => ({ data: null, error: { code: '42501', message: 'Sign in required' } }) }
    await expect(fetchAttendable(client)).rejects.toBeTruthy()
  })

  it('an archived event appears on /saved and on the dashboard card', () => {
    const events = [attendableFromRow(row())]
    expect(attendRows(events, new Set(), new Set(), TODAY).map((r) => [r.event.id, r.status])).toEqual([[41, 'pending']])
    expect(dashboardLogPrompts(events, new Set(), new Set(), TODAY).map((e) => e.id)).toEqual([41])
  })

  it('the snapshot comes from the RPC row: points confirmed from the event, society as organiser fallback', () => {
    const s = snapshotFromConference(sourceFromAttendable(row()), row().society)
    expect(s).toMatchObject({
      conference_id: 41, title: 'BCIS Advanced Cardiovascular Intervention', organiser: 'BCIS', start_date: '2026-11-20', end_date: '2026-11-21',
      location: 'Manchester Central, Manchester', format: 'in_person', event_type: 'conference', specialty: 'Cardiology',
      cpd_points: 12, points_source: 'event', points_status: 'confirmed',
    })
    expect(snapshotFromConference(sourceFromAttendable(row({ organiser_name: 'BCIS Council' })), 'BCIS').organiser).toBe('BCIS Council')
    expect(snapshotFromConference(sourceFromAttendable(row({ venue_name: null, city: null, country: 'Germany' }))).location).toBe('Germany')
    expect(snapshotFromConference(sourceFromAttendable(row({ cpd_points: null }))).points_status).toBe('needs_input')
  })

  it('addAttended snapshots an archived event without reading conferences', async () => {
    const tables: string[] = []
    const inserted: unknown[] = []
    const client = {
      from: (t: string) => {
        tables.push(t)
        return {
          select: () => ({ eq: () => ({ maybeSingle: async () => ({ data: null, error: null }) }) }),
          insert: (v: unknown) => { inserted.push(v); return { select: () => ({ single: async () => ({ data: { id: 'n', ...(v as object) }, error: null }) }) } },
        }
      },
    }
    const src = sourceFromAttendable(row())
    const r = await addAttended(client as never, src, src.society)
    expect(r.created).toBe(true)
    expect(tables.every((t) => t === 'cpd_entries')).toBe(true)
    expect(inserted[0]).toMatchObject({ conference_id: 41, cpd_points: 12, points_status: 'confirmed', organiser: 'BCIS' })
    expect(JSON.stringify(inserted[0])).not.toMatch(/price|currency|tier/i)
  })
})

// ---- B2: a details save never wipes points entered through the needs-points prompt ---------------------------------

describe('B2 details panel and points', () => {
  it('opening the panel re-syncs the form from the current entry and clears errors', () => {
    const after = { ...entry(), ...pointsPatch('6') } as CpdEntry
    const opened = openPanelState(after)
    expect(opened.values.points).toBe('6')
    expect(opened.baseline).toEqual(opened.values)
    expect(opened.errors).toEqual({})
  })

  it('points entered through the prompt, then another field saved: points are not sent', () => {
    const before = entry()
    const staleForm = formFromEntry(before) // what the card held since it mounted (points '')
    const after = { ...before, ...pointsPatch('6') } as CpdEntry // prompt -> 6 / user / confirmed
    const opened = openPanelState(after)
    const patch = buildEditPatch(after, { ...opened.values, certificate_note: 'CERT-1' }, opened.baseline)
    expect(patch).toMatchObject({ certificate_note: 'CERT-1' })
    for (const k of ['cpd_points', 'points_source', 'points_status']) expect(patch).not.toHaveProperty(k)
    // even a form snapshot taken before the prompt was used never sends its unchanged points
    const stale = buildEditPatch(after, { ...staleForm, certificate_note: 'CERT-1' }, staleForm)
    for (const k of ['cpd_points', 'points_source', 'points_status']) expect(stale).not.toHaveProperty(k)
  })

  it('a real change in the panel still updates the points', () => {
    const after = { ...entry(), ...pointsPatch('6') } as CpdEntry
    const opened = openPanelState(after)
    expect(buildEditPatch(after, { ...opened.values, points: '7.5' }, opened.baseline)).toMatchObject({ cpd_points: 7.5, points_source: 'user', points_status: 'confirmed' })
    expect(buildEditPatch(after, { ...opened.values, points: '' }, opened.baseline)).toMatchObject({ cpd_points: null, points_status: 'needs_input' })
  })
})

// ---- L1: real dates within 1990–2100; the current period is always listed ------------------------------------------

describe('L1 dates and periods', () => {
  const form = (start: string, end = '') => ({ ...emptyForm(start), title: 'T', end_date: end })
  it('accepts 1990-01-01 and 2100-12-31, rejects dates outside 1990–2100', () => {
    expect(validateCpdForm(form('1990-01-01', '2100-12-31'))).toEqual({})
    expect(validateCpdForm(form('1989-12-31')).start_date).toBeTruthy()
    expect(validateCpdForm(form('2101-01-01')).start_date).toBeTruthy()
    expect(validateCpdForm(form('0001-01-01')).start_date).toBeTruthy()
    expect(validateCpdForm(form('2026-01-01', '2101-01-01')).end_date).toBeTruthy()
    expect(validateCpdForm(form('2026-02-30')).start_date).toBeTruthy()
  })
  it('the current period is always listed, even with a far-past or far-future stored date', () => {
    for (const odd of ['0001-01-01', '1900-06-01', '9999-12-31']) {
      const cal = listPeriods([{ start_date: odd }], 'calendar', 4, TODAY)
      expect(cal.map((p) => p.label)).toContain('2026')
      const app = listPeriods([{ start_date: odd }], 'appraisal', 4, TODAY)
      expect(app.map((p) => p.label)).toContain('2026/27')
    }
  })
  it('builds back from the latest period to the earliest in-range entry', () => {
    const list = listPeriods([{ start_date: '1990-06-01' }, { start_date: '2030-01-01' }], 'calendar', 1, TODAY)
    expect(list[0].label).toBe('2030')
    expect(list[list.length - 1].label).toBe('1990')
    expect(list).toHaveLength(41)
  })
})

// ---- L2: fetchEntries pages past PostgREST's 1000-row cap ----------------------------------------------------------

function pagedClient(total: number, failOnPage = -1) {
  const rows = Array.from({ length: total }, (_, i) => ({ id: `id-${i}`, start_date: '2026-01-01' }))
  const ranges: [number, number][] = []
  const orders: unknown[] = []
  const chain = {
    select: () => chain,
    order: (...a: unknown[]) => { orders.push(a); return chain },
    range: async (from: number, to: number) => {
      ranges.push([from, to])
      if (ranges.length - 1 === failOnPage) return { data: null, error: { message: 'boom' } }
      return { data: rows.slice(from, Math.min(to + 1, from + 1000)), error: null } // the server cap
    },
  }
  return { db: { from: () => chain }, ranges, orders }
}

describe('L2 fetchEntries paging', () => {
  it('reads 2,500 entries in 1000-row pages', async () => {
    const c = pagedClient(2500)
    const r = await fetchEntries(c.db)
    expect(r.ok).toBe(true)
    expect(r.data).toHaveLength(2500)
    expect(new Set(r.data!.map((e) => e.id)).size).toBe(2500)
    expect(c.ranges).toEqual([[0, 999], [1000, 1999], [2000, 2999]])
    expect(c.orders.length).toBeGreaterThanOrEqual(2) // start_date + a unique tiebreaker for stable pages
  })
  it('stops after an exactly-full last page, and on a short first page', async () => {
    const full = pagedClient(1000)
    expect((await fetchEntries(full.db)).data).toHaveLength(1000)
    expect(full.ranges).toEqual([[0, 999], [1000, 1999]])
    const few = pagedClient(3)
    expect((await fetchEntries(few.db)).data).toHaveLength(3)
    expect(few.ranges).toEqual([[0, 999]])
  })
  it('fails as a whole when any page fails', async () => {
    expect((await fetchEntries(pagedClient(2500, 1).db)).ok).toBe(false)
  })
})

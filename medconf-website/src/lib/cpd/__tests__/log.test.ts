import { describe, it, expect, vi } from 'vitest'
import type { CpdEntry } from '@/lib/cpd/types'
import { SITE_NAME } from '@/lib/site'
import { entriesInPeriod, listPeriods, periodContaining, periodSlug } from '@/lib/cpd/period'
import { computeTotals } from '@/lib/cpd/totals'
import { buildCpdCsv, cpdCsvFilename, csvCell, CSV_BOM } from '@/lib/cpd/csv'
import {
  buildEditPatch, buildManualEntry, deleteEntry, emptyForm, formFromEntry, groupByMonth, insertEntry,
  parsePoints, pointsPatch, updateEntry, validateCpdForm,
} from '@/lib/cpd/entries'

function entry(over: Partial<CpdEntry> = {}): CpdEntry {
  return {
    id: 'e1', user_id: 'u1', conference_id: 10, title: 'Annual meeting', organiser: 'RCP', start_date: '2027-03-02', end_date: null,
    location: 'London', format: 'in_person', event_type: 'conference', specialty: 'Cardiology', cpd_points: 6, points_source: 'event',
    points_status: 'confirmed', cpd_category: 'clinical', reflection: null, certificate_note: null,
    created_at: '2027-03-03T10:00:00Z', updated_at: '2027-03-03T10:00:00Z', ...over,
  }
}

describe('period (D5)', () => {
  it('an appraisal year starting April puts 2 March 2027 in 2026/27', () => {
    const p = periodContaining('2027-03-02', 'appraisal', 4)
    expect(p).toMatchObject({ label: '2026/27', start: '2026-04-01', end: '2027-03-31' })
  })
  it('1 April starts the next appraisal year; 31 March ends the old one', () => {
    expect(periodContaining('2027-04-01', 'appraisal', 4).label).toBe('2027/28')
    expect(periodContaining('2027-03-31', 'appraisal', 4).label).toBe('2026/27')
  })
  it('handles other start months and a January start as a calendar year', () => {
    expect(periodContaining('2026-08-15', 'appraisal', 8)).toMatchObject({ label: '2026/27', start: '2026-08-01', end: '2027-07-31' })
    expect(periodContaining('2026-08-15', 'appraisal', 1)).toMatchObject({ label: '2026', end: '2026-12-31' })
    expect(periodContaining('2026-02-28', 'appraisal', 3)).toMatchObject({ label: '2025/26', end: '2026-02-28' })
  })
  it('calendar year', () => {
    expect(periodContaining('2027-03-02', 'calendar', 4)).toMatchObject({ label: '2027', start: '2027-01-01', end: '2027-12-31' })
  })
  it('falls back to April for a bad start month', () => {
    expect(periodContaining('2027-03-02', 'appraisal', 99).label).toBe('2026/27')
  })
  it('lists periods newest first from the earliest entry to today, including empty years in between', () => {
    const list = listPeriods([entry({ start_date: '2024-06-01' })], 'appraisal', 4, '2026-12-13')
    expect(list.map(p => p.label)).toEqual(['2026/27', '2025/26', '2024/25'])
  })
  it('lists the current period when there are no entries, and a future entry too', () => {
    expect(listPeriods([], 'calendar', 4, '2026-12-13').map(p => p.label)).toEqual(['2026'])
    expect(listPeriods([entry({ start_date: '2027-05-01' })], 'calendar', 4, '2026-12-13').map(p => p.label)).toEqual(['2027', '2026'])
  })
  it('filters entries by start date, inclusive of both ends', () => {
    const p = periodContaining('2027-03-02', 'appraisal', 4)
    const rows = [entry({ id: 'a', start_date: '2026-04-01' }), entry({ id: 'b', start_date: '2027-03-31' }), entry({ id: 'c', start_date: '2027-04-01' }), entry({ id: 'd', start_date: '2026-03-31' })]
    expect(entriesInPeriod(rows, p).map(e => e.id)).toEqual(['a', 'b'])
  })
  it('slug for the file name', () => expect(periodSlug({ label: '2026/27' })).toBe('2026-27'))
})

describe('totals (D2, D4)', () => {
  it('counts confirmed points only and reports needs_input separately', () => {
    const t = computeTotals([
      entry({ id: '1', cpd_points: 6 }),
      entry({ id: '2', cpd_points: 1.5, points_source: 'user' }),
      entry({ id: '3', cpd_points: null, points_status: 'needs_input', points_source: null }),
    ])
    expect(t.points).toBe(7.5)
    expect(t.events).toBe(3)
    expect(t.needingPoints).toBe(1)
  })
  it('does not drift on tenths', () => {
    expect(computeTotals([entry({ cpd_points: 0.1 }), entry({ id: '2', cpd_points: 0.2 })]).points).toBe(0.3)
  })
  it('a needs_input row that somehow carries a number is still not counted', () => {
    expect(computeTotals([entry({ cpd_points: 5, points_status: 'needs_input' })]).points).toBe(0)
  })
  it('a manual entry (no conference) counts in totals; no specialty -> Other, listed last', () => {
    const t = computeTotals([
      entry({ id: '1', cpd_points: 2, specialty: 'Cardiology' }),
      entry({ id: '2', conference_id: null, cpd_points: 10, specialty: null, event_type: 'course' }),
      entry({ id: '3', cpd_points: 4, specialty: 'Oncology', event_type: null }),
    ])
    expect(t.points).toBe(16)
    expect(t.bySpecialty.map(r => [r.label, r.events, r.points])).toEqual([['Oncology', 1, 4], ['Cardiology', 1, 2], ['Other', 1, 10]])
    expect(t.byType.map(r => r.label)).toContain('Course')
    expect(t.byType.find(r => r.key === 'other')?.events).toBe(1)
  })
  it('empty period', () => {
    expect(computeTotals([])).toMatchObject({ points: 0, events: 0, needingPoints: 0, bySpecialty: [], byType: [] })
  })
})

describe('csv (D7, CSV half)', () => {
  it('starts with a UTF-8 BOM, uses CRLF and ends with CRLF', () => {
    const out = buildCpdCsv([entry()])
    expect(out.startsWith(CSV_BOM)).toBe(true)
    expect(out.endsWith('\r\n')).toBe(true)
    expect(out.split('\r\n')).toHaveLength(3) // header, row, trailing empty
    expect(out).not.toMatch(/[^\r]\n/)
  })
  it('quotes commas, quotes and new lines (RFC 4180) and keeps £ and accents', () => {
    const out = buildCpdCsv([entry({
      title: 'Heart, "lung" & liver — £250 course',
      organiser: 'Société Française de Cardiologie',
      reflection: 'Line one\nLine two, with comma\r\nand "quote"',
      location: 'Zürich',
    })])
    expect(out).toContain('"Heart, ""lung"" & liver — £250 course"')
    expect(out).toContain('Société Française de Cardiologie')
    expect(out).toContain('"Line one\nLine two, with comma\r\nand ""quote"""')
    expect(out).toContain('Zürich')
  })
  it('has one header and one row per entry, with every column', () => {
    const rows = buildCpdCsv([entry({ id: 'a' }), entry({ id: 'b', title: 'Zed' })]).split('\r\n').filter(Boolean)
    expect(rows).toHaveLength(3)
    expect(rows[0].replace(CSV_BOM, '')).toBe(`Title,Organiser,Start date,End date,Location,Format,Type,Specialty,CPD points,Points status,Points source,Category,Certificate note,Reflection,${SITE_NAME} event ID,Added,Last updated`)
  })
  it('writes blanks for missing values and the points status for needs_input', () => {
    const row = buildCpdCsv([entry({ conference_id: null, cpd_points: null, points_status: 'needs_input', points_source: null, organiser: null })]).split('\r\n')[1]
    expect(row).toContain(',Needs points,')
    expect(row.startsWith('Annual meeting,,2027-03-02')).toBe(true)
  })
  it('defuses spreadsheet formulas', () => {
    expect(csvCell('=SUM(A1)')).toBe("'=SUM(A1)")
    expect(csvCell('@x')).toBe("'@x")
    expect(csvCell('-1.5')).toBe('-1.5')
    expect(csvCell('- not a number')).toBe("'- not a number")
  })
  it('filename follows the period', () => {
    expect(cpdCsvFilename({ label: '2026/27' })).toBe('medconf-cpd-2026-27.csv')
    expect(cpdCsvFilename({ label: '2026' })).toBe('medconf-cpd-2026.csv')
  })
  it('only contains what it is given (period filtering happens first)', () => {
    const p = periodContaining('2027-03-02', 'appraisal', 4)
    const rows = entriesInPeriod([entry({ title: 'In' }), entry({ id: 'x', title: 'Out', start_date: '2025-01-01' })], p)
    const out = buildCpdCsv(rows)
    expect(out).toContain('In,')
    expect(out).not.toContain('Out,')
  })
})

describe('add-event form validation (D4)', () => {
  it('requires a title and a start date', () => {
    const errs = validateCpdForm(emptyForm())
    expect(errs.title).toBeTruthy()
    expect(errs.start_date).toBeTruthy()
  })
  it('rejects an end date before the start, bad points and over-long reflections', () => {
    const v = { ...emptyForm('2027-03-05'), title: 'X', end_date: '2027-03-01', points: '1.25', reflection: 'a'.repeat(10001) }
    const errs = validateCpdForm(v)
    expect(errs.end_date).toBeTruthy()
    expect(errs.points).toBeTruthy()
    expect(errs.reflection).toBeTruthy()
  })
  it('accepts a minimal valid form and a one-decimal points value', () => {
    expect(validateCpdForm({ ...emptyForm('2027-03-05'), title: 'Local teaching' })).toEqual({})
    expect(validateCpdForm({ ...emptyForm('2027-03-05'), title: 'T', points: '1.5' })).toEqual({})
  })
  it('rejects a date that does not exist', () => {
    expect(validateCpdForm({ ...emptyForm('2027-02-30'), title: 'T' }).start_date).toBeTruthy()
  })
  it('a manual entry has no conference link and counts points as the user\'s', () => {
    const e = buildManualEntry({ ...emptyForm('2027-03-05'), title: ' Local teaching ', points: '2', location: 'Online', format: 'online' })
    expect(e).toMatchObject({ conference_id: null, title: 'Local teaching', cpd_points: 2, points_source: 'user', points_status: 'confirmed', specialty: null, location: 'Online', format: 'online', end_date: null })
  })
  it('a manual entry without points needs them', () => {
    expect(buildManualEntry({ ...emptyForm('2027-03-05'), title: 'T' })).toMatchObject({ cpd_points: null, points_status: 'needs_input', points_source: null })
  })
})

describe('points rules (D2)', () => {
  it('parsePoints', () => {
    expect(parsePoints('')).toBeNull()
    expect(parsePoints('1,5')).toBe(1.5)
    expect(parsePoints('0')).toBe(0)
    expect(parsePoints('abc')).toBe('invalid')
    expect(parsePoints('1000')).toBe('invalid')
    expect(parsePoints('-1')).toBe('invalid')
  })
  it('entering points on a needs_input entry confirms it with source user', () => {
    expect(pointsPatch('3')).toEqual({ cpd_points: 3, points_source: 'user', points_status: 'confirmed' })
  })
  it('clearing points returns the entry to needs_input', () => {
    expect(pointsPatch('')).toEqual({ cpd_points: null, points_source: null, points_status: 'needs_input' })
  })
  it('editing event-sourced points sets source user; leaving them alone keeps the source', () => {
    const e = entry({ cpd_points: 6, points_source: 'event' })
    expect(buildEditPatch(e, { ...formFromEntry(e), points: '5.5' })).toMatchObject({ cpd_points: 5.5, points_source: 'user', points_status: 'confirmed' })
    const same = buildEditPatch(e, { ...formFromEntry(e), title: 'New title' })
    expect(same).not.toHaveProperty('points_source')
    expect(same).not.toHaveProperty('cpd_points')
    expect(same.title).toBe('New title')
  })
})

describe('grouping', () => {
  it('groups by month, newest first', () => {
    const g = groupByMonth([entry({ id: 'a', start_date: '2027-01-05' }), entry({ id: 'b', start_date: '2027-03-02' }), entry({ id: 'c', start_date: '2027-03-20' })])
    expect(g.map(x => x.label)).toEqual(['March 2027', 'January 2027'])
    expect(g[0].entries.map(e => e.id)).toEqual(['c', 'b'])
  })
})

describe('database calls (D6, D11)', () => {
  function fake(result: { data?: unknown; error?: unknown }) {
    const chain: Record<string, unknown> = {}
    const fns = ['select', 'insert', 'update', 'delete', 'eq', 'order', 'limit']
    for (const f of fns) chain[f] = vi.fn(() => chain)
    chain.single = vi.fn(async () => result)
    chain.then = (res: (v: unknown) => unknown) => Promise.resolve(result).then(res)
    return { db: { from: vi.fn(() => chain) }, chain }
  }
  it('update sends only the patch for that id (reflection autosave)', async () => {
    const { db, chain } = fake({ data: entry({ reflection: 'hello' }), error: null })
    const r = await updateEntry(db, 'e1', { reflection: 'hello' })
    expect(db.from).toHaveBeenCalledWith('cpd_entries')
    expect(chain.update).toHaveBeenCalledWith({ reflection: 'hello' })
    expect(chain.eq).toHaveBeenCalledWith('id', 'e1')
    expect(r.ok).toBe(true)
    expect(r.data?.reflection).toBe('hello')
  })
  it('reports failure on error or throw, never leaking details', async () => {
    expect((await updateEntry(fake({ error: { message: 'x' } }).db, 'e1', {})).ok).toBe(false)
    expect((await insertEntry({ from: () => { throw new Error('net') } }, buildManualEntry({ ...emptyForm('2027-03-05'), title: 'T' }))).ok).toBe(false)
    expect((await deleteEntry(fake({ error: { message: 'x' } }).db, 'e1')).ok).toBe(false)
  })
  it('an entry whose conference link was removed still carries its snapshot (D11)', () => {
    const orphan = entry({ conference_id: null })
    const csv = buildCpdCsv([orphan])
    expect(csv).toContain('Annual meeting,RCP,2027-03-02')
    expect(computeTotals([orphan]).points).toBe(6)
    expect(groupByMonth([orphan])[0].entries[0].title).toBe('Annual meeting')
  })
})

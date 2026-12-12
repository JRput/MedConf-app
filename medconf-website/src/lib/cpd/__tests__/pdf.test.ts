import { describe, expect, it } from 'vitest'
import { buildPdfModel, formatPdfDate, pdfFilename, pdfSafe } from '../pdf'
import type { CpdEntry } from '../types'

function entry(over: Partial<CpdEntry> & { id: string }): CpdEntry {
  return {
    user_id: 'u',
    conference_id: null,
    title: 'Title',
    organiser: null,
    start_date: '2026-06-01',
    end_date: null,
    location: null,
    format: null,
    event_type: 'conference',
    specialty: null,
    cpd_points: 6,
    points_source: 'event',
    points_status: 'confirmed',
    cpd_category: 'clinical',
    reflection: null,
    certificate_note: null,
    created_at: '2026-06-02T00:00:00Z',
    updated_at: '2026-06-02T00:00:00Z',
    ...over,
  }
}

const period = { label: '2026/27', start: '2026-04-01', end: '2027-03-31' }

describe('buildPdfModel', () => {
  const entries = [
    entry({ id: 'b', title: 'Second', start_date: '2026-09-10', cpd_points: 2.5, reflection: 'Learned a lot.' }),
    entry({ id: 'a', title: 'First', start_date: '2026-05-01', organiser: 'RCP', event_type: 'course', cpd_points: 6 }),
    entry({ id: 'c', title: 'Needs points', start_date: '2026-12-01', cpd_points: null, points_status: 'needs_input' }),
    entry({ id: 'd', title: 'Outside', start_date: '2027-03-02'.replace('2027', '2028') }),
    entry({ id: 'e', title: 'Before', start_date: '2026-03-31' }),
  ]

  it('keeps only the period, oldest first, with totals', () => {
    const m = buildPdfModel(entries, period, { userName: ' Dr Jai Rajput ', includeReflections: true })
    expect(m.rows.map((r) => r.title)).toEqual(['First', 'Second', 'Needs points'])
    expect(m.totals).toEqual({ points: 8.5, events: 3, needingPoints: 1 })
    expect(m.heading).toBe('CPD log - Dr Jai Rajput')
    expect(m.subheading).toBe('2026/27 (1 Apr 2026 to 31 Mar 2027)')
    expect(m.rows[0]).toMatchObject({ date: '1 May 2026', organiser: 'RCP', type: 'Course', points: '6', status: 'Confirmed' })
    expect(m.rows[1].points).toBe('2.5')
    expect(m.rows[2]).toMatchObject({ points: '', status: 'Points needed' })
  })

  it('includes reflections only when the toggle is on', () => {
    expect(buildPdfModel(entries, period, { userName: null, includeReflections: true }).reflections).toEqual([
      { heading: '10 Sep 2026 - Second', text: 'Learned a lot.' },
    ])
    expect(buildPdfModel(entries, period, { userName: null, includeReflections: false }).reflections).toEqual([])
  })

  it('handles no name and no entries', () => {
    const m = buildPdfModel([], period, { userName: null, includeReflections: true })
    expect(m.heading).toBe('CPD log')
    expect(m.totals).toEqual({ points: 0, events: 0, needingPoints: 0 })
  })
})

describe('helpers', () => {
  it('formats dates and filenames', () => {
    expect(formatPdfDate('2026-12-05')).toBe('5 Dec 2026')
    expect(pdfFilename(period)).toBe('medconf-cpd-log-2026-27.pdf')
  })
  it('maps punctuation outside Latin-1 to safe characters', () => {
    expect(pdfSafe('“A” – b… 中')).toBe('"A" - b... ?')
    expect(pdfSafe('café')).toBe('café')
  })
})

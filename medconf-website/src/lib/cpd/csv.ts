// Brief D — CPD log CSV export. Pure: RFC 4180 quoting, CRLF, UTF-8 BOM so Excel opens it cleanly.
import { SITE_NAME } from '@/lib/site'
import type { CpdEntry } from './types'
import { periodSlug } from './period'

export const CSV_BOM = '﻿'

export const FORMAT_LABELS: Record<string, string> = { in_person: 'In person', online: 'Online', hybrid: 'Hybrid' }
export const CATEGORY_LABELS: Record<string, string> = { clinical: 'Clinical', non_clinical: 'Non-clinical', personal: 'Personal' }
const TYPE_LABELS: Record<string, string> = { conference: 'Conference', course: 'Course', workshop: 'Workshop', webinar: 'Webinar', other: 'Other' }

export const CSV_HEADER = [
  'Title', 'Organiser', 'Start date', 'End date', 'Location', 'Format', 'Type', 'Specialty',
  'CPD points', 'Points status', 'Points source', 'Category', 'Certificate note', 'Reflection',
  `${SITE_NAME} event ID`, 'Added', 'Last updated',
] as const

/**
 * One cell. Text starting with = + @ (or "-" that is not a number), tab or CR is
 * prefixed with an apostrophe so a spreadsheet never runs it as a formula.
 */
export function csvCell(value: string | number | null | undefined): string {
  let s = value == null ? '' : String(value)
  if (/^[=+@\t\r]/.test(s) || (/^-/.test(s) && !/^-\d+(\.\d+)?$/.test(s))) s = `'${s}`
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

export function csvRow(e: CpdEntry): string {
  return [
    e.title, e.organiser, e.start_date, e.end_date, e.location,
    e.format ? FORMAT_LABELS[e.format] ?? e.format : '',
    e.event_type ? TYPE_LABELS[e.event_type] ?? e.event_type : '',
    e.specialty,
    e.cpd_points == null ? '' : Number(e.cpd_points).toString(),
    e.points_status === 'needs_input' ? 'Needs points' : 'Confirmed',
    e.points_source === 'user' ? 'Entered by me' : e.points_source === 'event' ? 'From the event listing' : '',
    e.cpd_category ? CATEGORY_LABELS[e.cpd_category] ?? e.cpd_category : '',
    e.certificate_note, e.reflection,
    e.conference_id, e.created_at, e.updated_at,
  ].map(csvCell).join(',')
}

/** The whole file as text (BOM + header + rows, CRLF, trailing CRLF). `entries` must already be filtered to the period. */
export function buildCpdCsv(entries: CpdEntry[]): string {
  const sorted = [...entries].sort((a, b) => a.start_date.localeCompare(b.start_date) || a.title.localeCompare(b.title))
  return CSV_BOM + [CSV_HEADER.join(','), ...sorted.map(csvRow)].join('\r\n') + '\r\n'
}

export function cpdCsvFilename(period: { label: string }): string {
  return `medconf-cpd-${periodSlug(period)}.csv`
}

/** Browser download. */
export function downloadCpdCsv(entries: CpdEntry[], period: { label: string }): void {
  const blob = new Blob([buildCpdCsv(entries)], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = cpdCsvFilename(period)
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

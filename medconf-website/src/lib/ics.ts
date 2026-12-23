// src/lib/ics.ts
// Tiny client-side ICS (RFC 5545) generator. We emit one VEVENT for
// the conference itself, plus a second VEVENT for the abstract deadline
// when present (folks tend to want both on their calendar so an
// approaching deadline shows up alongside the conference itself).
//
// Two entry points, one body of rules:
//   generateIcs(conference)   — the detail page's "Export .ics" button
//   generateIcsFeed(events[]) — /calendar's "Export all", every saved event
//                               in a single VCALENDAR
// Both go through `icsEvents()`, so a one-event download and a 40-event feed
// agree on UIDs, all-day handling and escaping.

import { SITE_NAME } from '@/lib/site'
import type { Conference, CourseSession } from './types'
import { CANCEL_NOTICE_TEXT, MAY_BE_CANCELLED_TAG, hasCancelNotice } from '@/lib/cancel-notice'
import type { DirectoryEvent } from './directory'

function pad(n: number): string {
  return n < 10 ? `0${n}` : String(n)
}

function dateOnly(iso: string): string {
  // YYYY-MM-DD → YYYYMMDD
  return iso.slice(0, 10).replace(/-/g, '')
}

function nowIcs(): string {
  const d = new Date()
  return `${d.getUTCFullYear()}${pad(d.getUTCMonth() + 1)}${pad(d.getUTCDate())}T${pad(d.getUTCHours())}${pad(d.getUTCMinutes())}${pad(d.getUTCSeconds())}Z`
}

function dayAfter(iso: string): string {
  // Adds a day for ICS all-day events (DTEND is exclusive)
  const d = new Date(iso + 'T00:00:00Z')
  d.setUTCDate(d.getUTCDate() + 1)
  return `${d.getUTCFullYear()}${pad(d.getUTCMonth() + 1)}${pad(d.getUTCDate())}`
}

function escapeText(s: string): string {
  return s.replace(/\\/g, '\\\\').replace(/\n/g, '\\n').replace(/,/g, '\\,').replace(/;/g, '\\;')
}

const encoder = new TextEncoder()

function fold(line: string): string {
  // ICS lines should not exceed 75 octets (UTF-8 bytes, not characters). Fold longer ones with
  // CRLF + space; a continuation line spends one octet on its leading space. Never splits a
  // code point. Pure-ASCII lines come out exactly as before.
  if (encoder.encode(line).length <= 75) return line
  const chunks: string[] = []
  let cur = ''
  let curBytes = 0
  let limit = 75
  for (const ch of line) {
    const b = encoder.encode(ch).length
    if (curBytes + b > limit) {
      chunks.push(cur)
      cur = ''
      curBytes = 0
      limit = 74
    }
    cur += ch
    curBytes += b
  }
  if (cur) chunks.push(cur)
  return chunks.join('\r\n ')
}

/**
 * The common shape both entry points reduce to. `Conference` rows and the
 * `DirectoryEvent` view-model carry the same facts under different names, so
 * normalising once here is what keeps a single download and the whole-calendar
 * feed from drifting apart.
 */
interface IcsEvent {
  id: number
  name: string
  startDate: string | null
  endDate: string | null
  abstractDeadline: string | null
  /** Earliest future early-bird price end (date only; never an amount). */
  earlyBirdDeadline?: string | null
  location: string
  description?: string | null
  url?: string | null
}

/**
 * The session a course "happens" at next: the earliest session starting today or later (the same
 * rule as the database's reminder_target). A course's own start/end span its whole published
 * schedule, which can be a year, so calendar exports and structured data use this instead.
 * Null for non-courses, courses without sessions, or when every session is past.
 */
export function nextCourseSession<S extends Pick<CourseSession, 'start_date' | 'end_date'>>(
  c: Pick<Conference, 'event_type'>,
  sessions: readonly S[] | undefined | null,
  today: string = new Date().toISOString().slice(0, 10),
): S | null {
  if (c.event_type !== 'course' || !sessions?.length) return null
  const upcoming = sessions.filter((s) => s.start_date && s.start_date >= today)
  if (!upcoming.length) return null
  return upcoming.reduce((a, b) => (b.start_date < a.start_date ? b : a))
}

/** The event title as the .ics AND the Google Calendar link carry it: one helper so the two never drift. */
export function icsEventTitle(name: string, flagged: boolean): string {
  return flagged ? `${name} (${MAY_BE_CANCELLED_TAG.toLowerCase()})` : name
}

function fromConference(c: Conference, sessions?: readonly CourseSession[]): IcsEvent {
  const next = nextCourseSession(c, sessions)
  // D4-BRK fix wave 1 (L3): the detail page's single-event export carries the same "(may be cancelled)" SUMMARY
  // suffix and notice DESCRIPTION as the feed (fromDirectoryEvent) while conferences.cancel_notice is set; the
  // event's own description follows the notice. Unflagged output is unchanged.
  const flagged = hasCancelNotice(c.cancel_notice)
  return {
    id: c.id,
    name: icsEventTitle(c.conference_name, flagged),
    startDate: next ? next.start_date : c.start_date,
    endDate: next ? (next.end_date ?? next.start_date) : c.end_date,
    abstractDeadline: c.abstract_deadline,
    location: [c.venue_name, c.city, c.region].filter(Boolean).join(', ') || (c.event_format === 'online' ? 'Online' : ''),
    description: flagged ? `${CANCEL_NOTICE_TEXT}.${c.description ? `\n\n${c.description}` : ''}` : c.description,
    url: c.booking_url,
  }
}

function fromDirectoryEvent(e: DirectoryEvent, siteUrl?: string): IcsEvent {
  return {
    id: e.id,
    // D4-FEED: a flagged event carries the notice in every entry's SUMMARY (abstract / early-bird build on name)
    // and in the main entry's DESCRIPTION. Unflagged output is unchanged.
    name: icsEventTitle(e.name, !!e.mayBeCancelled),
    description: e.mayBeCancelled ? `${CANCEL_NOTICE_TEXT}.` : null,
    startDate: e.startDate,
    endDate: e.endDate,
    abstractDeadline: e.abstractDeadline,
    earlyBirdDeadline: e.nextEarlyBirdDeadline ?? null,
    location: [e.city, e.region].filter(Boolean).join(', ') || (e.format === 'online' ? 'Online' : ''),
    // The view-model has no description/booking link; the event's own page is
    // the useful thing to carry into an external calendar anyway.
    // A server caller (the subscribable feed) passes its own absolute site URL.
    url: siteUrl ? new URL(e.href, siteUrl).toString() : typeof window === 'undefined' ? null : new URL(e.href, window.location.origin).toString(),
  }
}

/** The VEVENT block(s) for one event: the event itself, plus its abstract deadline. */
function icsEvents(e: IcsEvent, stamp: string): string[] {
  const lines: string[] = []

  // All-day event; DTEND is exclusive, hence the +1 day.
  if (e.startDate) {
    const end = e.endDate && e.endDate >= e.startDate ? e.endDate : e.startDate
    lines.push('BEGIN:VEVENT')
    lines.push(`UID:medconf-${e.id}@medconf`)
    lines.push(`DTSTAMP:${stamp}`)
    lines.push(`DTSTART;VALUE=DATE:${dateOnly(e.startDate)}`)
    lines.push(`DTEND;VALUE=DATE:${dayAfter(end)}`)
    lines.push(fold(`SUMMARY:${escapeText(e.name)}`))
    if (e.location) lines.push(fold(`LOCATION:${escapeText(e.location)}`))
    if (e.description) lines.push(fold(`DESCRIPTION:${escapeText(e.description)}`))
    if (e.url) lines.push(fold(`URL:${e.url}`))
    lines.push('END:VEVENT')
  }

  // A separate VEVENT so an approaching deadline shows up on its own date
  // rather than being buried in the conference's description.
  if (e.abstractDeadline) {
    lines.push('BEGIN:VEVENT')
    lines.push(`UID:medconf-${e.id}-abstract@medconf`)
    lines.push(`DTSTAMP:${stamp}`)
    lines.push(`DTSTART;VALUE=DATE:${dateOnly(e.abstractDeadline)}`)
    lines.push(`DTEND;VALUE=DATE:${dayAfter(e.abstractDeadline)}`)
    lines.push(fold(`SUMMARY:${escapeText(`Abstract deadline: ${e.name}`)}`))
    if (e.url) lines.push(fold(`URL:${e.url}`))
    lines.push('END:VEVENT')
  }

  // An all-day marker on the day the early-bird price ends. Date only: no amount or tier text.
  if (e.earlyBirdDeadline) {
    lines.push('BEGIN:VEVENT')
    lines.push(`UID:medconf-${e.id}-earlybird@medconf`)
    lines.push(`DTSTAMP:${stamp}`)
    lines.push(`DTSTART;VALUE=DATE:${dateOnly(e.earlyBirdDeadline)}`)
    lines.push(`DTEND;VALUE=DATE:${dayAfter(e.earlyBirdDeadline.slice(0, 10))}`)
    lines.push(fold(`SUMMARY:${escapeText(`Early-bird price ends \u2014 ${e.name}`)}`))
    if (e.url) lines.push(fold(`URL:${e.url}`))
    lines.push('END:VEVENT')
  }

  return lines
}

function wrapCalendar(body: string[], name?: string): string {
  const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//MedConf//EN', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH']
  if (name) {
    // Non-standard but near-universally honoured, and it is the difference
    // between "MedConf saved events" and "Untitled calendar" in the import
    // dialog of every client people actually use.
    lines.push(fold(`X-WR-CALNAME:${escapeText(name)}`))
  }
  lines.push(...body)
  lines.push('END:VCALENDAR')
  return lines.join('\r\n')
}

export function generateIcs(c: Conference, sessions?: readonly CourseSession[]): string {
  return wrapCalendar(icsEvents(fromConference(c, sessions), nowIcs()))
}

/**
 * One VCALENDAR holding every event passed in — /calendar's "Export all".
 * Undated saves are skipped silently: there is nothing to put on a calendar
 * date, and inventing one would misfile the event in the user's real diary.
 */
export function generateIcsFeed(
  events: readonly DirectoryEvent[],
  name = `${SITE_NAME} saved events`,
  opts: { siteUrl?: string } = {},
): string {
  const stamp = nowIcs()
  const body = events
    .filter((e) => e.startDate || e.abstractDeadline || e.nextEarlyBirdDeadline)
    .flatMap((e) => icsEvents(fromDirectoryEvent(e, opts.siteUrl), stamp))
  return wrapCalendar(body, name)
}

/** How many of these events will actually appear in the feed. */
export function icsFeedCount(events: readonly DirectoryEvent[]): number {
  return events.filter((e) => e.startDate || e.abstractDeadline || e.nextEarlyBirdDeadline).length
}

export interface KeyDateIcsEntry {
  kind: string
  /** "Abstracts close", "Early bird ends", "Starts" */
  label: string
  /** YYYY-MM-DD */
  date: string
}

/**
 * The event page's "Add all to calendar": ONE calendar, one all-day VEVENT per key date. The UID is stable per
 * event and kind (and distinct from the single-event export's UIDs, so importing both never overwrites one with
 * the other). The description carries the event page URL.
 */
export function generateKeyDatesIcs(opts: {
  eventId: number
  eventName: string
  /** Absolute URL of the event page. */
  url?: string | null
  dates: readonly KeyDateIcsEntry[]
  /** The event carries a cancellation notice: same "(may be cancelled)" suffix and notice as the other exports. */
  mayBeCancelled?: boolean
}): string {
  const stamp = nowIcs()
  const body: string[] = []
  const suffix = opts.mayBeCancelled ? ` (${MAY_BE_CANCELLED_TAG.toLowerCase()})` : ''
  for (const d of opts.dates) {
    body.push('BEGIN:VEVENT')
    body.push(`UID:medconf-${opts.eventId}-keydate-${d.kind}@medconf`)
    body.push(`DTSTAMP:${stamp}`)
    body.push(`DTSTART;VALUE=DATE:${dateOnly(d.date)}`)
    body.push(`DTEND;VALUE=DATE:${dayAfter(d.date.slice(0, 10))}`)
    body.push(fold(`SUMMARY:${escapeText(`${d.label}: ${opts.eventName}${suffix}`)}`))
    body.push(
      fold(
        `DESCRIPTION:${escapeText(
          `${opts.mayBeCancelled ? `${CANCEL_NOTICE_TEXT}.\n\n` : ''}${d.label} for ${opts.eventName}.${opts.url ? `\nEvent page: ${opts.url}` : ''}`,
        )}`,
      ),
    )
    if (opts.url) body.push(fold(`URL:${opts.url}`))
    body.push('END:VEVENT')
  }
  return wrapCalendar(body, `${opts.eventName} \u2014 key dates`)
}

function triggerDownload(ics: string, filename: string) {
  const blob = new Blob([ics], { type: 'text/calendar;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function slugify(s: string): string {
  return s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60)
}

export function downloadIcs(c: Conference, sessions?: readonly CourseSession[]) {
  triggerDownload(generateIcs(c, sessions), `${slugify(c.conference_name) || 'conference'}.ics`)
}

/** Download every saved event as a single importable file. */
export function downloadIcsFeed(events: readonly DirectoryEvent[], filename = 'medconf-saved-events.ics') {
  triggerDownload(generateIcsFeed(events), filename)
}

/** Download the event's key dates as one importable file. */
export function downloadKeyDatesIcs(opts: Parameters<typeof generateKeyDatesIcs>[0]) {
  triggerDownload(generateKeyDatesIcs(opts), `${slugify(opts.eventName) || 'event'}-key-dates.ics`)
}

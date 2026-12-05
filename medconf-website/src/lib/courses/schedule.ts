// src/lib/courses/schedule.ts
// How a course-hub course (Resus Council, RCSEng, ALSG …) describes WHEN and WHERE it runs when it
// has no ordinary date, or runs at many places. One small module so the copy and the per-title rules
// live in a single tested place; components only render what this returns.
//
// Data contract (migration 20261205000004): conferences / directory_events carry
//   schedule_type  'sessions' | 'local_centres' | 'none_published' | null
//   location_count, location_regions, location_sample (<= 3 towns), location_region_counts {region: n}
// The website never reads or shows individual centres.

import type { Conference } from '../types'

export const SCHEDULE_TYPES = ['sessions', 'local_centres', 'none_published'] as const
export type ScheduleType = (typeof SCHEDULE_TYPES)[number]

/** `scraper_sources.society` code of the Resus Council hub (the anonymous preview carries no source id). */
export const RESUS_SOCIETY = 'Resus Council UK'

/** scraper_sources.id of the Resus Council course hub. */
export const RESUS_SOURCE_ID = 29

export type ScheduleNoticeKind = 'local_centres' | 'none_published' | 'invitation_only' | 'no_schedule'

export interface ScheduleNotice {
  kind: ScheduleNoticeKind
  /** Main line, replaces the date row. Null = no date line at all. */
  headline: string | null
  /** One extra line, e.g. "9 centres in Yorkshire and the Humber". */
  regionLine: string | null
  cta: { label: string; href: string } | null
}

/** The slice of a course row these rules read. */
export type ScheduleInput = Pick<Conference, 'conference_name' | 'source_id' | 'source_url' | 'booking_url' | 'start_date' | 'event_format'> & {
  schedule_type?: ScheduleType | null
  location_count?: number | null
  location_sample?: string[] | null
  location_region_counts?: Record<string, number> | null
}

const COURSE_PAGE_CTA = 'View the course page on the Resus Council site'

// Title rules for Resus pages that have no schedule widget (schedule_type stays NULL for them).
const GIC_RE = /\bGIC\b|generic instructor course/i
const BLSI_RE = /\bBLSi\b|basic life support instructor/i
const ANAPHYLAXIS_RE = /anaphylaxis/i

export function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`
}

function coursePageUrl(c: Pick<ScheduleInput, 'source_url' | 'booking_url'>): string | null {
  return c.source_url || c.booking_url || null
}

/** "In person" / "Hybrid" prefix; null for any other format. */
function formatPrefix(format: ScheduleInput['event_format']): string | null {
  if (format === 'hybrid') return 'Hybrid'
  if (format === 'in_person') return 'In person'
  return null
}

/**
 * "9 centres in Yorkshire and the Humber" for the region(s) the visitor filtered by. Only regions that
 * the course actually has centres in are named; null when none do (or none selected).
 */
export function centresInRegionLine(
  counts: Record<string, number> | null | undefined,
  selectedRegions: readonly string[]
): string | null {
  if (!counts || selectedRegions.length === 0) return null
  const hits = selectedRegions
    .map((r) => ({ region: r, n: Number(counts[r]) }))
    .filter((h) => Number.isFinite(h.n) && h.n > 0)
  if (hits.length === 0) return null
  if (hits.length === 1) return `${plural(hits[0].n, 'centre', 'centres')} in ${hits[0].region}`
  const [first, ...rest] = hits
  return [`${plural(first.n, 'centre', 'centres')} in ${first.region}`, ...rest.map((h) => `${h.n} in ${h.region}`)].join(', ')
}

/**
 * The event page's replacement for the date/location rows, or null for an ordinary event.
 * `selectedRegions` is the directory region filter carried on the event link (?region=).
 */
export function scheduleNotice(c: ScheduleInput, hasSessions: boolean, selectedRegions: readonly string[] = []): ScheduleNotice | null {
  const href = coursePageUrl(c)

  if (c.schedule_type === 'local_centres') {
    const n = c.location_count && c.location_count > 0 ? c.location_count : null
    const parts = [formatPrefix(c.event_format), 'Dates set by local course centres']
    if (n) parts.push(`Run at ${plural(n, 'centre', 'centres')} across the UK`)
    return {
      kind: 'local_centres',
      headline: parts.filter(Boolean).join(' · '),
      regionLine: centresInRegionLine(c.location_region_counts, selectedRegions),
      cta: href ? { label: 'Find a centre near you on the Resus Council site', href } : null,
    }
  }

  if (c.schedule_type === 'none_published') {
    return {
      kind: 'none_published',
      headline: 'No courses currently listed on the Resus Council site — check back later',
      regionLine: null,
      cta: href ? { label: COURSE_PAGE_CTA, href } : null,
    }
  }

  // Resus pages with no schedule widget: schedule_type is NULL, there are no sessions and no date.
  if (c.source_id === RESUS_SOURCE_ID && !c.schedule_type && !hasSessions && !c.start_date) {
    if (GIC_RE.test(c.conference_name)) {
      return {
        kind: 'invitation_only',
        headline: 'By invitation after an RCUK provider course',
        regionLine: null,
        cta: href ? { label: COURSE_PAGE_CTA, href } : null,
      }
    }
    if (BLSI_RE.test(c.conference_name) || ANAPHYLAXIS_RE.test(c.conference_name)) {
      return {
        kind: 'no_schedule',
        headline: null,
        regionLine: null,
        cta: href ? { label: COURSE_PAGE_CTA, href } : null,
      }
    }
  }

  return null
}

/** True for a course whose sessions run in more than one city. */
export function isMultiLocation(c: { schedule_type?: ScheduleType | null; location_count?: number | null }): boolean {
  return c.schedule_type === 'sessions' && (c.location_count ?? 0) > 1
}

/** "{N} locations · e.g. Manchester, London, Leeds +{M} more" (the "+M more" part only when M > 0). */
export function multiLocationLine(count: number, sample: readonly string[] | null | undefined): string {
  const towns = (sample ?? []).filter(Boolean)
  let line = `${count} locations`
  if (towns.length) line += ` · e.g. ${towns.join(', ')}`
  const more = count - towns.length
  if (towns.length && more > 0) line += ` +${more} more`
  return line
}

/** Short label for the directory's date slot; null when the course has an ordinary date. */
export function undatedLabel(scheduleType: ScheduleType | null | undefined): string | null {
  if (scheduleType === 'local_centres') return 'Local centres'
  if (scheduleType === 'none_published') return 'No dates listed'
  return null
}

/** Region values for the `?region=` param on an event link: only the shapes that benefit from it. */
export function eventLinkRegions(
  row: { schedule_type?: ScheduleType | null; location_count?: number | null },
  selected: readonly string[]
): string[] {
  if (!selected.length) return []
  return row.schedule_type === 'local_centres' || isMultiLocation(row) ? [...selected] : []
}

/** Parse ?region= (string or repeated) into a clean, de-duplicated list, capped. */
export function parseRegionParam(raw: string | string[] | undefined): string[] {
  const list = Array.isArray(raw) ? raw : raw ? [raw] : []
  const out: string[] = []
  for (const v of list) {
    const t = v.trim().slice(0, 60)
    if (t && !out.includes(t)) out.push(t)
    if (out.length >= 12) break
  }
  return out
}

/**
 * The signed-out teaser's version of `scheduleNotice`: built from the public preview fields only. The
 * preview carries no source or booking URL, so the notice never has a button; the Resus title rules
 * (GIC, BLSi, anaphylaxis) key off the society code because the preview has no source id.
 */
export function teaserScheduleNotice(event: {
  conference_name: string
  society: string | null
  event_format: Conference['event_format']
  start_date: string | null
  schedule_type?: ScheduleType | null
  location_count?: number | null
}): ScheduleNotice | null {
  const notice = scheduleNotice(
    {
      conference_name: event.conference_name,
      source_id: event.society === RESUS_SOCIETY ? RESUS_SOURCE_ID : 0,
      source_url: '',
      booking_url: null,
      start_date: event.start_date,
      event_format: event.event_format,
      schedule_type: event.schedule_type,
      location_count: event.location_count,
    },
    false
  )
  return notice ? { ...notice, cta: null } : null
}

/** Homepage row meta: the course's own label instead of a missing date; "N locations" appended to a date. */
export function teaserRowMeta(
  dateText: string,
  row: { schedule_type?: ScheduleType | null; location_count?: number | null }
): string {
  const undated = undatedLabel(row.schedule_type)
  if (undated) return undated
  if (isMultiLocation(row) && row.location_count) return `${dateText} · ${row.location_count} locations`
  return dateText
}

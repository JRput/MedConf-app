// src/lib/event-metadata.ts
//
// Title, description and main address of a public event page, as search engines and shared links show them. Pure.

import type { Metadata } from 'next'
import { todayIso } from '@/lib/calendar'
import { formatDateRange } from '@/lib/format'
import { SITE_NAME, SITE_URL } from '@/lib/site'
import type { Conference } from '@/lib/types'

export type EventMetaFields = Pick<Conference, 'id' | 'conference_name' | 'description' | 'start_date' | 'end_date' | 'event_format' | 'city' | 'region'> &
  Partial<Pick<Conference, 'is_on_demand' | 'schedule_type' | 'abstract_deadline' | 'abstract_opens' | 'abstract_opens_text'>>

/** A longer span is a run of separate sessions or an access period, not one event's dates. */
const MAX_EVENT_DAYS = 14
const DAY = 86_400_000

/**
 * "Scottish Orthodontic Conference, 5 Mar 2027, Glasgow". The date and place are left out where a single one would
 * mislead: on-demand events (the start date is when access ends), courses run on several dates or at several places.
 */
export function eventTitle(c: EventMetaFields): string {
  if (c.is_on_demand || c.schedule_type) return c.conference_name
  const days = c.start_date && c.end_date ? (Date.parse(c.end_date) - Date.parse(c.start_date)) / DAY : 0
  const when = c.start_date && days <= MAX_EVENT_DAYS ? formatDateRange(c.start_date, c.end_date) : null
  const where = c.event_format === 'online' ? 'Online' : c.city
  const known = where && c.conference_name.toLowerCase().includes(where.toLowerCase())
  return [c.conference_name, when, known ? null : where].filter(Boolean).join(', ')
}

/** The public page shows an abstract deadline that has not passed: the title says so, because people search for it. */
const showsDeadline = (c: EventMetaFields, today: string) => !!c.abstract_deadline && c.abstract_deadline >= today

/**
 * Nothing to read yet: no summary, no abstract dates, and no date or no place. Search engines are asked to skip the page
 * until it has some; sitemap_events() (migration 20261231000001) leaves out the same pages.
 */
export function isEmptyEventPage(c: EventMetaFields): boolean {
  if (c.description?.trim() || c.abstract_deadline || c.abstract_opens || c.abstract_opens_text?.trim() || c.schedule_type) return false
  return !c.start_date || (c.event_format !== 'online' && !c.city?.trim())
}

export function eventMetadata(c: EventMetaFields, today: string = todayIso()): Metadata {
  const when = formatDateRange(c.start_date, c.end_date)
  const where = c.event_format === 'online' ? 'Online' : [c.city, c.region].filter(Boolean).join(', ')
  const description = c.description?.slice(0, 160) ?? [c.conference_name, when, where].filter(Boolean).join(' · ')
  // The site also answers at its old address: this names the copy search engines should list.
  const url = `${SITE_URL.replace(/\/+$/, '')}/conferences/${c.id}`
  return {
    title: `${eventTitle(c)}${showsDeadline(c, today) ? ': abstract deadline' : ''} — ${SITE_NAME}`,
    description,
    alternates: { canonical: url },
    ...(isEmptyEventPage(c) ? { robots: { index: false, follow: true } } : {}),
    openGraph: { title: c.conference_name, description, url, type: 'website' },
    twitter: { card: 'summary', title: c.conference_name, description },
  }
}

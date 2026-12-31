// src/lib/event-public.ts
//
// The ONLY fields an anonymous visitor's event page may be built from. The
// detail page renders from this selector when there is no session, so locked
// values (fees, CPD, how to submit, venue, links, sessions) never enter the
// anonymous component tree or the RSC payload. Add a key here only if it is
// fine to show on a public, indexable page.

import type { Conference } from '@/lib/types'
import type { ScheduleType } from '@/lib/courses/schedule'
import { hasCancelNotice } from '@/lib/cancel-notice'

export const DESCRIPTION_EXCERPT_MAX = 300

export interface PublicEventFields {
  id: number
  conference_name: string
  specialty: string | null
  event_type: Conference['event_type']
  event_format: Conference['event_format']
  is_flagship: boolean
  is_on_demand: boolean
  start_date: string | null
  end_date: string | null
  city: string | null
  region: string | null
  society: string | null
  /** Course-hub display fields only (no centre list, no regions). `location_sample` is set only for 'sessions'. */
  schedule_type: ScheduleType | null
  location_count: number | null
  location_sample: string[] | null
  description_excerpt: string | null
  /**
   * The event's own page carries a cancellation notice (event_preview().may_be_cancelled, migration 20261213000006).
   * A flag only: the notice text itself is never public. Optional: absent before the migration (→ no notice).
   */
  may_be_cancelled?: boolean
  country?: string | null
  /** Whether a venue is stored, never which one: the locked panel names it only when there is one. */
  has_venue?: boolean
  /** The abstract dates are public (owner, 30 Dec 2026); the note, how to submit and its links are not. */
  abstract_deadline?: string | null
  abstract_opens?: string | null
  /** The organiser's words when there is no exact day: "in early March", "soon", "later". */
  abstract_opens_text?: string | null
}

/** Trim to at most `max` chars on a word boundary, with an ellipsis when cut. */
export function excerpt(text: string | null | undefined, max = DESCRIPTION_EXCERPT_MAX): string | null {
  const t = text?.replace(/\s+/g, ' ').trim()
  if (!t) return null
  if (t.length <= max) return t
  const cut = t.slice(0, max - 1)
  const lastSpace = cut.lastIndexOf(' ')
  return `${(lastSpace > max * 0.6 ? cut.slice(0, lastSpace) : cut).trimEnd()}…`
}

export function publicEventFields(row: Conference, society: string | null = null): PublicEventFields {
  return {
    id: row.id,
    conference_name: row.conference_name,
    specialty: row.specialty,
    event_type: row.event_type,
    event_format: row.event_format,
    is_flagship: row.is_flagship,
    is_on_demand: row.is_on_demand,
    start_date: row.start_date,
    end_date: row.end_date,
    city: row.city,
    region: row.region,
    society,
    schedule_type: row.schedule_type ?? null,
    location_count: row.location_count ?? null,
    location_sample: row.schedule_type === 'sessions' ? (row.location_sample ?? null) : null,
    description_excerpt: excerpt(row.description),
    may_be_cancelled: hasCancelNotice(row.cancel_notice),
    country: row.country ?? null,
    has_venue: row.event_format !== 'online' && !!row.venue_name?.trim(),
    abstract_deadline: row.abstract_deadline,
    abstract_opens: row.abstract_opens ?? null,
    abstract_opens_text: row.abstract_opens_text ?? null,
  }
}

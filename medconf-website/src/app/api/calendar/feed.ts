// Row shape and mapping for calendar_feed_events (kept out of route.ts: Next allows only handlers there).
import type { DirectoryEvent } from '@/lib/directory'

export interface CalendarFeedRow {
  id: number
  conference_name: string
  start_date: string | null
  end_date: string | null
  city: string | null
  region: string | null
  event_format: DirectoryEvent['format']
  abstract_deadline: string | null
  next_early_bird_deadline: string | null
  /** conferences.cancel_notice IS NOT NULL (migration 20261214000010); absent before it is applied = false. */
  may_be_cancelled?: boolean | null
}

/** Map a feed row onto the DirectoryEvent fields the ICS builder reads (same names as directory_events). */
export function feedRowToEvent(r: CalendarFeedRow): DirectoryEvent {
  return {
    id: r.id,
    name: r.conference_name,
    href: `/conferences/${r.id}`,
    specialty: null,
    eventType: 'conference',
    isFlagship: false,
    isOnDemand: false,
    isSoldOut: false,
    startDate: r.start_date,
    endDate: r.end_date,
    format: r.event_format,
    city: r.city,
    region: r.region,
    society: null,
    priceMin: null,
    priceMax: null,
    currency: 'GBP',
    cpdAccredited: false,
    cpdPoints: null,
    abstractDeadline: r.abstract_deadline,
    abstractDeadlineNote: null,
    abstractOpen: false,
    nextEarlyBirdDeadline: r.next_early_bird_deadline,
    ...(r.may_be_cancelled === true ? { mayBeCancelled: true } : {}),
  }
}

// "Add to Google Calendar" link for the event page. A pure URL builder: no network, no user data.
// The .ics download (src/lib/ics.ts) stays the route for Apple Calendar and everything else.
import { nextCourseSession } from '@/lib/ics'
import { SITE_URL } from '@/lib/site'
import type { Conference, CourseSession } from '@/lib/types'

const GOOGLE_RENDER = 'https://calendar.google.com/calendar/render'

function compact(iso: string): string {
  return iso.slice(0, 10).replace(/-/g, '')
}

/** All-day end dates in Google's template are EXCLUSIVE, so the last day + 1 (UTC maths: no DST drift). */
function dayAfter(iso: string): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + 1)
  return d.toISOString().slice(0, 10).replace(/-/g, '')
}

/**
 * Google Calendar "create event" URL for a conference (a course hub uses its next session, exactly as the .ics
 * does). Null when there is no start date: an abstract-deadline-only event is only offered through the .ics.
 */
export function googleCalendarUrl(
  c: Conference,
  sessions?: readonly CourseSession[],
  siteUrl: string = SITE_URL,
): string | null {
  const next = nextCourseSession(c, sessions)
  const start = next ? next.start_date : c.start_date
  if (!start) return null
  const end = (next ? (next.end_date ?? next.start_date) : c.end_date) || start
  // Same place text as the .ics (the full page is signed-in only; no more is exposed here).
  const location =
    [c.venue_name, c.city, c.region].filter(Boolean).join(', ') || (c.event_format === 'online' ? 'Online' : '')

  const params = new URLSearchParams({
    action: 'TEMPLATE',
    text: c.conference_name,
    dates: `${compact(start)}/${dayAfter(end < start ? start : end)}`,
    details: `Event page: ${siteUrl.replace(/\/+$/, '')}/conferences/${c.id}`,
  })
  if (location) params.set('location', location)
  return `${GOOGLE_RENDER}?${params.toString()}`
}

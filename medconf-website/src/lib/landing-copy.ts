// src/lib/landing-copy.ts
// Copy shared by the public landing pages' server and client components (a plain constant module, so the
// client bundle does not pull in the server data helpers in lib/landing.ts).

/** The sign-up call to action (Brief E §5). The only place the words fees / CPD points / deadlines appear on the page. */
export const LANDING_CTA_TEXT = 'Create a free account to see fees, CPD points and abstract deadlines'

/** Rows the public landing pages list (ticket R-T4): the database function returns at most this many. */
export const LANDING_SHOWN = 10

/** Blurred placeholder rows under the list when more events exist than are shown. */
export const LANDING_PLACEHOLDER_ROWS = 5

/**
 * The sign-in card over the blurred rows (owner's wording, ticket R-T4): "[N] more [subject] events in the next
 * 12 months — create a free account to see them all, plus fees, CPD points and abstract deadlines."
 * `hidden` = total − LANDING_SHOWN; `subject` = the page's display name (specialty label / society short code).
 * One hidden event reads "1 more … event".
 */
export function landingMoreText(hidden: number, subject: string): string {
  const n = Math.max(0, Math.floor(hidden))
  return `${n.toLocaleString('en-GB')} more ${subject} ${n === 1 ? 'event' : 'events'} in the next 12 months — create a free account to see them all, plus fees, CPD points and abstract deadlines.`
}

/**
 * Generic stand-ins for the blurred rows: never event data (the real rows after the tenth are never fetched).
 * Blur is presentation only, so these strings are all the HTML carries.
 */
export const LANDING_PLACEHOLDERS: ReadonlyArray<{ name: string; meta: string }> = [
  { name: 'Upcoming conference', meta: 'Dates · Place' },
  { name: 'Upcoming course for members', meta: 'Dates · Place' },
  { name: 'Upcoming study day', meta: 'Dates · Place' },
  { name: 'Upcoming workshop for members', meta: 'Dates · Place' },
  { name: 'Upcoming meeting', meta: 'Dates · Place' },
]

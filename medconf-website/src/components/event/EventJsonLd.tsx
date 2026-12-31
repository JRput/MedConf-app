import type { Conference, CourseSession, PricingTier } from '@/lib/types'
import { isOnRequestTier } from '@/lib/conference-helpers'
import { nextCourseSession } from '@/lib/ics'
import { formatVenue } from '@/lib/venue-display'

type JsonLdConference = Pick<
  Conference,
  'conference_name' | 'description' | 'start_date' | 'end_date' | 'event_format' | 'is_sold_out' | 'city' | 'region'
> &
  Partial<Pick<Conference, 'event_type'>> &
  // The listing society's full name.
  { society_name?: string | null; url?: string } &
  Partial<Pick<Conference, 'venue_name' | 'venue_address' | 'country' | 'organiser_url' | 'booking_url'>>

/**
 * schema.org Event JSON-LD for search engines — dates, location, offers.
 * `anonymous` (signed-out render): no Offer, no venue name and no organiser
 * URL, so structured data never carries the values the page itself locks. It says nothing about whether the event
 * is free either way: the page doesn't.
 */
export function EventJsonLd({
  conference,
  tiers = [],
  anonymous = false,
  sessions,
}: {
  conference: JsonLdConference
  tiers?: PricingTier[]
  /** Course sessions: a course's endDate is its NEXT session's end, not the end of the whole schedule. */
  sessions?: readonly CourseSession[]
  anonymous?: boolean
}) {
  const c = conference
  const next = nextCourseSession({ event_type: c.event_type ?? 'conference' }, sessions)
  const prices = anonymous ? [] : tiers.filter((t) => !isOnRequestTier(t)).map((t) => Number(t.price_gbp)).filter((n) => Number.isFinite(n))
  const priceMin = prices.length ? Math.min(...prices) : undefined
  const currency = tiers.find((t) => t.currency)?.currency ?? 'GBP'

  const location =
    c.event_format === 'online'
      ? { '@type': 'VirtualLocation', url: c.organiser_url ?? undefined }
      : {
          '@type': 'Place',
          name: formatVenue(c).name ?? c.city ?? undefined,
          address: c.venue_address
            ? {
                '@type': 'PostalAddress',
                streetAddress: c.venue_address,
                addressLocality: c.city ?? undefined,
                addressRegion: c.region ?? undefined,
                addressCountry: c.country ?? undefined,
              }
            : c.city || c.region || c.country
              ? {
                  '@type': 'PostalAddress',
                  addressLocality: c.city ?? undefined,
                  addressRegion: c.region ?? undefined,
                  addressCountry: c.country ?? undefined,
                }
              : undefined,
        }

  const json = {
    '@context': 'https://schema.org',
    '@type': 'Event',
    name: c.conference_name,
    description: c.description ?? undefined,
    startDate: c.start_date ?? undefined,
    endDate: next ? (next.end_date ?? next.start_date) : (c.end_date ?? c.start_date ?? undefined),
    eventAttendanceMode:
      c.event_format === 'online'
        ? 'https://schema.org/OnlineEventAttendanceMode'
        : c.event_format === 'hybrid'
          ? 'https://schema.org/MixedEventAttendanceMode'
          : 'https://schema.org/OfflineEventAttendanceMode',
    // Sold out is an offer's availability (below), not an event status.
    eventStatus: 'https://schema.org/EventScheduled',
    location,
    url: c.url,
    organizer: c.society_name ? { '@type': 'Organization', name: c.society_name } : undefined,
    offers:
      priceMin !== undefined
        ? {
            '@type': 'Offer',
            price: priceMin,
            priceCurrency: currency,
            url: c.organiser_url ?? c.booking_url ?? undefined,
            availability: c.is_sold_out ? 'https://schema.org/SoldOut' : 'https://schema.org/InStock',
          }
        : undefined,
  }

  // JSON.stringify output could contain a literal "</script>" if a scraped
  // title/description ever included it, which would break out of the tag —
  // escape forward slashes in that sequence so the payload stays inert.
  const safeJson = JSON.stringify(json).replace(/<\/script/gi, '<\\/script')

  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: safeJson }} />

}

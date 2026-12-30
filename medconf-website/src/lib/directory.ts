// src/lib/directory.ts
// The view-model the directory primitives render. Keeping it separate from the
// raw `Conference` row means EventRow/EventCardCompact do not have to know how
// pricing tiers are joined, how societies are folded, or where the link points —
// W2 can change all of that without touching a component.

import type { Conference, PricingTier } from './types'
import { isAbstractEffectivelyOpen, isOnRequestTier } from './conference-helpers'
import { eventLinkRegions, isMultiLocation, type ScheduleType } from './courses/schedule'
import type { HeadlinePrice } from './headline-prices'
import type { GradePrice } from './grade-pricing'
import { formatVenueCard } from './venue-display'
import { hasCancelNotice } from './cancel-notice'

export interface DirectoryEvent {
  id: number
  name: string
  href: string
  specialty: string | null
  eventType: Conference['event_type']
  isFlagship: boolean
  isOnDemand: boolean
  isSoldOut: boolean
  startDate: string | null
  endDate: string | null
  format: Conference['event_format']
  city: string | null
  /** Venue name (card line is "venue, city"); absent on teaser/preview-built events. */
  venueName?: string | null
  region: string | null
  society: string | null
  /** scraper_sources.id; set for rows built from the directory view. */
  sourceId?: number | null
  priceMin: number | null
  priceMax: number | null
  currency: string
  cpdAccredited: boolean
  cpdPoints: number | null
  abstractDeadline: string | null
  abstractDeadlineNote: string | null
  abstractOpen: boolean
  /** The exact day submissions open, and the organiser's words when there is no exact day. */
  abstractOpens?: string | null
  abstractOpensText?: string | null
  // Added in W2a for the server-side directory query layer (directory-query.ts).
  // Optional because toDirectoryEvent() (the original W1 builder, still used
  // by code that already has full Conference + PricingTier[] in hand) doesn't
  // populate them — only directoryEventFromRow() does.
  /** Place scope from the view (online / uk / international / unknown). */
  country?: 'uk' | 'international' | 'unknown' | 'online'
  /** Lowest tier converted to GBP (null when no tier is convertible). Used for the "approx. £" hint. */
  priceFromGbp?: number | null
  sourceShortName?: string | null
  /** Organiser's own site (falls back to the booking URL) — used for "See organiser site" prompts. */
  organiserUrl?: string | null
  /** When the row was first added (ISO timestamp, from the view's created_at); null/absent when unknown. Drives the "New" chip. */
  createdAt?: string | null
  /** Earliest future early-bird price end (YYYY-MM-DD), from the view; null/absent when none. */
  nextEarlyBirdDeadline?: string | null
  /** Course-hub display fields (see lib/courses/schedule.ts). */
  scheduleType?: ScheduleType | null
  locationCount?: number | null
  locationSample?: string[] | null
  /**
   * Up to three headline prices chosen from the event's tiers for today's booking phase
   * (lib/headline-prices.ts); absent or empty = no summary. Added by resolveDirectory's one extra tiers query.
   */
  headline?: HeadlinePrice[] | null
  /**
   * The event's own page carries a cancellation notice (view column may_be_cancelled / conferences.cancel_notice,
   * migration 20261213000006). Absent or false = no "May be cancelled" tag.
   */
  mayBeCancelled?: boolean
  /**
   * UX Brief E §2: the lowest price of the tiers that match the signed-in user's grade (lib/grade-pricing.ts
   * gradePriceFrom), shown as "from £X for <grade>" instead of the overall minimum. Absent = no confident match.
   */
  gradePrice?: GradePrice | null
  /**
   * Kinetic D2: how many stored price rows the event has (the number the event page's fee table lists), counted from
   * the tiers resolveDirectory's headline query ALREADY fetched. Absent = unknown (not queried, query failed, or that
   * query hit its row cap on this event); 0 = none stored. Display only ("See all N prices").
   */
  tierCount?: number
}

/**
 * Build the view-model from a row plus its pricing tiers.
 *
 * `price_gbp` is a DECIMAL column, and PostgREST can hand `numeric` back as a
 * string — so coerce rather than trusting the declared type (see code audit
 * §2.4). A tier we cannot turn into a finite number is dropped, not rendered
 * as NaN.
 */
export function toDirectoryEvent(
  c: Conference,
  opts: { tiers?: PricingTier[]; society?: string | null } = {}
): DirectoryEvent {
  const prices = (opts.tiers ?? [])
    .filter((t) => !isOnRequestTier(t)) // OB3: an on-request rate is never the "from" price
    .map((t) => Number(t.price_gbp))
    .filter((n) => Number.isFinite(n))

  const currency = opts.tiers?.find((t) => t.currency)?.currency ?? 'GBP'

  return {
    id: c.id,
    name: c.conference_name,
    href: `/conferences/${c.id}`,
    specialty: c.specialty,
    eventType: c.event_type,
    isFlagship: c.is_flagship,
    isOnDemand: c.is_on_demand,
    isSoldOut: c.is_sold_out,
    startDate: c.start_date,
    endDate: c.end_date,
    format: c.event_format,
    city: c.city,
    venueName: c.venue_name,
    region: c.region,
    society: opts.society ?? null,
    priceMin: prices.length ? Math.min(...prices) : null,
    priceMax: prices.length ? Math.max(...prices) : null,
    currency,
    cpdAccredited: c.cpd_accredited,
    cpdPoints: c.cpd_points,
    abstractDeadline: c.abstract_deadline,
    abstractDeadlineNote: c.abstract_deadline_note,
    abstractOpen: isAbstractEffectivelyOpen(c),
    ...(c.abstract_opens ? { abstractOpens: c.abstract_opens } : {}),
    ...(c.abstract_opens_text ? { abstractOpensText: c.abstract_opens_text } : {}),
    organiserUrl: c.organiser_url ?? c.booking_url ?? null,
    ...(hasCancelNotice(c.cancel_notice) ? { mayBeCancelled: true } : {}),
  }
}

/**
 * Build the view-model directly from a `directory_events` DB view row (see
 * supabase/migrations/20261002000000_directory_query_layer.sql) — used by
 * queryDirectory() in directory-query.ts. The view already joins the min
 * price tier and society, so there's no second `tiers` argument like
 * toDirectoryEvent() above needs.
 */
export function directoryEventFromRow(row: DirectoryEventRow): DirectoryEvent {
  const priceFrom = row.price_from == null ? null : Number(row.price_from)
  return {
    id: row.id,
    name: row.conference_name,
    href: `/conferences/${row.id}`,
    specialty: row.specialty,
    eventType: row.event_type,
    isFlagship: row.is_flagship,
    isOnDemand: row.is_on_demand,
    isSoldOut: row.is_sold_out,
    startDate: row.start_date,
    endDate: row.end_date,
    format: row.event_format,
    city: row.city,
    venueName: row.venue_name,
    region: row.region,
    society: row.society,
    sourceId: row.source_id,
    priceMin: priceFrom != null && Number.isFinite(priceFrom) ? priceFrom : null,
    priceMax: priceFrom != null && Number.isFinite(priceFrom) ? priceFrom : null, // view only carries the MIN tier; see directory-query.ts
    currency: row.price_currency ?? 'GBP',
    cpdAccredited: row.cpd_accredited,
    cpdPoints: row.cpd_points,
    abstractDeadline: row.abstract_deadline,
    abstractDeadlineNote: row.abstract_deadline_note,
    abstractOpen: row.abstract_open && (!row.abstract_deadline || row.abstract_deadline >= new Date().toISOString().slice(0, 10)),
    ...(row.abstract_opens ? { abstractOpens: row.abstract_opens } : {}),
    ...(row.abstract_opens_text ? { abstractOpensText: row.abstract_opens_text } : {}),
    country: row.place_scope ?? row.country_guess,
    priceFromGbp: row.price_from_gbp == null || !Number.isFinite(Number(row.price_from_gbp)) ? null : Number(row.price_from_gbp),
    sourceShortName: row.source_short_name,
    organiserUrl: row.organiser_url ?? row.booking_url ?? null,
    createdAt: row.created_at || null,
    nextEarlyBirdDeadline: row.next_early_bird_deadline ?? null,
    scheduleType: row.schedule_type ?? null,
    locationCount: row.location_count ?? null,
    locationSample: row.location_sample ?? null,
    // Only set when true, so rows from before migration 20261213000006 (no column) build exactly as before.
    ...(row.may_be_cancelled === true ? { mayBeCancelled: true } : {}),
  }
}

/**
 * directoryEventFromRow plus the visitor's directory region filter on the event link, for the course
 * shapes that use it (local-centre and multi-location courses). Not a `.map` callback: it takes the
 * regions as its second argument.
 */
export function directoryEventForFilters(row: DirectoryEventRow, selectedRegions: readonly string[]): DirectoryEvent {
  const ev = directoryEventFromRow(row)
  const regions = eventLinkRegions(row, selectedRegions)
  return regions.length ? { ...ev, href: eventHref(row.id, regions) } : ev
}

/** `/conferences/12`, or `/conferences/12?region=London&region=Scotland` when the visitor's region filter matters there. */
export function eventHref(id: number, regions: readonly string[] = []): string {
  if (!regions.length) return `/conferences/${id}`
  const qs = regions.map((r) => `region=${encodeURIComponent(r)}`).join('&')
  return `/conferences/${id}?${qs}`
}

/** Shape of a row selected from the `directory_events` view (see the migration). */
export interface DirectoryEventRow {
  id: number
  conference_name: string
  specialty: string | null
  event_type: Conference['event_type']
  start_date: string | null
  end_date: string | null
  start_time: string | null
  venue_name: string | null
  city: string | null
  region: string | null
  event_format: Conference['event_format']
  is_sold_out: boolean
  cpd_accredited: boolean
  cpd_points: number | null
  abstract_open: boolean
  abstract_deadline: string | null
  abstract_deadline_note: string | null
  organiser_url: string | null
  booking_url: string | null
  source_url: string
  description: string | null
  is_on_demand: boolean
  on_demand_original_date: string | null
  is_flagship: boolean
  created_at: string
  updated_at: string
  source_id: number | null
  society: string | null
  source_short_name: string | null
  price_from: number | string | null // PostgREST may hand DECIMAL back as a string
  price_currency: string | null
  /** Legacy guess, superseded by place_scope. Do not use. */
  country_guess?: 'uk' | 'international' | 'unknown'
  // Added by 20261204000004 (UX Brief A)
  is_non_clinical?: boolean
  country?: string | null
  place_scope?: 'online' | 'uk' | 'international' | 'unknown'
  price_from_gbp?: number | string | null
  price_from_currency?: string | null
  price_band?: 'unknown' | 'free' | 'under-100' | '100-300' | '300-500' | 'over-500'
  deadline_sort_key?: string | null
  // Added by UX Brief B
  next_early_bird_deadline?: string | null
  // Added by 20261205000004 (course locations)
  schedule_type?: ScheduleType | null
  location_count?: number | null
  location_regions?: string[] | null
  location_sample?: string[] | null
  location_region_counts?: Record<string, number> | null
  // Added by 20261213000006 (D3-T2): cancel_notice IS NOT NULL. Optional: absent before the migration.
  may_be_cancelled?: boolean | null
  // Added by 20261231000000 (abstract opening dates)
  abstract_opens?: string | null
  abstract_opens_text?: string | null
  abstract_opening_soon?: boolean | null
}

/** "Bristol" / "Bristol, South West" / "Online" — one place line, never blank. */
export function locationLine(
  e: Pick<DirectoryEvent, 'city' | 'region' | 'format'> & Partial<Pick<DirectoryEvent, 'scheduleType' | 'locationCount' | 'venueName'>>
): string | null {
  // A nationwide course never borrows one centre's city; the date slot already says "Local centres".
  if (e.scheduleType === 'local_centres') return null
  if (e.format === 'online') return null // FormatBadge already says "Online"
  if (isMultiLocation({ schedule_type: e.scheduleType, location_count: e.locationCount })) return `${e.locationCount} locations`
  // A named venue leads: "venue, city" (no address on the card, same whole-word dedupe as the event page).
  const venueLine = formatVenueCard({ venue_name: e.venueName, city: e.city })
  if (e.venueName && venueLine) return venueLine
  const parts = [e.city, e.region].filter(Boolean) as string[]
  // A region that just repeats the city adds nothing.
  const deduped = parts.filter((p, i) => parts.findIndex((q) => q.toLowerCase() === p.toLowerCase()) === i)
  return deduped.length ? deduped.join(', ') : null
}

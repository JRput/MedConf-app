// src/lib/landing.ts
//
// Public specialty and society pages (UX Brief E §5, owner decision 6). Server-safe: no React hooks, no
// 'use client'. Every anonymous read goes through ONE bounded SECURITY DEFINER function,
// public.landing_events(p_kind, p_key, p_specialty_raw) (migrations 20261213000008 + 20261214000020), which
// returns ONLY the public fields below for the next events (one fifth of them, 10 to 20: landingShown), plus total_count (how many
// match). The rows after those are never fetched, so they cannot be read from the page source (ticket R-T4).
// toLandingEvent() copies exactly the public keys, so a function that ever over-returns (a fee, CPD points, a
// deadline) still cannot reach the page tree, the RSC payload or the JSON-LD.
//
// Specialty mapping: the taxonomy exists only in TypeScript. A parent slug is expanded to its raw
// conferences.specialty values with the directory's own expandSpecialtyFilter() and passed to SQL as an
// array, exactly as the directory does for directory_facets(p_specialty_raw).
//
// Failure policy (as lib/preview.ts): PGRST202 (function not deployed yet) = 'missing' -> the page renders
// its empty state with noindex; any other error = 'error' -> the page throws so ISR keeps the last good copy.
// Logs carry the error code only, never data.

import { SITE_NAME } from '@/lib/site'
import { cache } from 'react'
import { expandSpecialtyFilter } from '@/lib/directory-query'
import { SPECIALTY_PARENTS, canonicalSpecialty, type SpecialtyParent } from '@/lib/taxonomy/specialties'
import { SOCIETIES, type SocietyInfo } from '@/lib/taxonomy/societies'
import type { EventType } from '@/lib/types'
import type { RpcClient } from '@/lib/preview'
import { SCHEDULE_TYPES, isMultiLocation, multiLocationLine, type ScheduleType } from '@/lib/courses/schedule'

export type LandingKind = 'specialty' | 'society'
export type LandingFormat = 'in_person' | 'online' | 'hybrid'

/** The ONLY keys a landing page may carry (owner decision 6: names, dates, places, society, format, type, location count/sample). */
export const LANDING_FIELDS = [
  'id',
  'conference_name',
  'start_date',
  'end_date',
  'city',
  'country',
  'event_format',
  'event_type',
  'society',
  // Course-hub place display (same rule as event_preview: the sample only for schedule_type 'sessions').
  'schedule_type',
  'location_count',
  'location_sample',
  // A boolean flag only, never the cancellation sentence.
  'may_be_cancelled',
] as const

export interface LandingEvent {
  id: number
  conference_name: string
  start_date: string
  end_date: string | null
  city: string | null
  country: string | null
  event_format: LandingFormat | null
  event_type: EventType | null
  society: string | null
  schedule_type: ScheduleType | null
  location_count: number | null
  /** Towns of a multi-location course; null unless schedule_type is 'sessions'. */
  location_sample: string[] | null
  may_be_cancelled: boolean
}

import { LANDING_CTA_TEXT, LANDING_MAX, landingMoreText, landingShown } from '@/lib/landing-copy'
export { LANDING_CTA_TEXT, landingShown }
/** Fewer upcoming events than this: the page is noindex and left out of the sitemap. */
export const LANDING_INDEX_MIN = 3

const FORMATS: readonly LandingFormat[] = ['in_person', 'online', 'hybrid']
const TYPES: readonly EventType[] = ['conference', 'course', 'workshop', 'degree']
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/

const str = (v: unknown, max = 500): string | null => (typeof v === 'string' && v.trim() ? v.trim().slice(0, max) : null)
const day = (v: unknown): string | null => {
  const s = typeof v === 'string' ? v.slice(0, 10) : null
  return s && ISO_DAY.test(s) ? s : null
}

/** Copy ONLY the public keys (and validate their shapes). Null for a row that is not a usable event. */
export function toLandingEvent(raw: unknown): LandingEvent | null {
  if (!raw || typeof raw !== 'object') return null
  const src = raw as Record<string, unknown>
  const id = typeof src.id === 'number' && Number.isInteger(src.id) && src.id > 0 ? src.id : null
  const name = str(src.conference_name)
  const start = day(src.start_date)
  if (id === null || !name || !start) return null
  const end = day(src.end_date)
  const st = SCHEDULE_TYPES.includes(src.schedule_type as ScheduleType) ? (src.schedule_type as ScheduleType) : null
  return {
    id,
    conference_name: name,
    start_date: start,
    // An end before the start is a data error: show the start date alone rather than a backwards range.
    end_date: end && end >= start ? end : null,
    city: str(src.city, 120),
    country: str(src.country, 120),
    event_format: FORMATS.includes(src.event_format as LandingFormat) ? (src.event_format as LandingFormat) : null,
    event_type: TYPES.includes(src.event_type as EventType) ? (src.event_type as EventType) : null,
    society: str(src.society, 100),
    schedule_type: st,
    location_count: typeof src.location_count === 'number' && Number.isInteger(src.location_count) && src.location_count >= 0 ? src.location_count : null,
    location_sample:
      st === 'sessions' && Array.isArray(src.location_sample)
        ? src.location_sample.filter((t): t is string => typeof t === 'string' && t.trim() !== '').map((t) => t.trim().slice(0, 120)).slice(0, 3)
        : null,
    may_be_cancelled: src.may_be_cancelled === true,
  }
}

// ---------------------------------------------------------------- which pages exist

/** A specialty page exists for every taxonomy parent except the catch-all "other". */
export function landingSpecialty(slug: string | null | undefined): SpecialtyParent | null {
  if (!slug || slug === 'other') return null
  const parent = SPECIALTY_PARENTS.find((p) => p.slug === slug)
  return parent && expandSpecialtyFilter([parent.slug]).length > 0 ? parent : null
}

/** A society page exists for every code in societies.ts except the 'Community' pseudo-society. */
export function landingSociety(code: string | null | undefined): SocietyInfo | null {
  if (!code || code === 'Community' || !Object.prototype.hasOwnProperty.call(SOCIETIES, code)) return null
  return SOCIETIES[code]
}

export const specialtyPagePath = (slug: string) => `/specialties/${encodeURIComponent(slug)}`
export const societyPagePath = (code: string) => `/societies/${encodeURIComponent(code)}`

/** Public page for a RAW stored specialty value (mapped to its parent the way the directory maps it), or null. */
export function specialtyPageForRaw(raw: string | null | undefined): string | null {
  if (!raw) return null
  const { parent } = canonicalSpecialty(raw)
  return landingSpecialty(parent) ? specialtyPagePath(parent) : null
}

export function societyPageFor(code: string | null | undefined): string | null {
  return landingSociety(code) ? societyPagePath(code as string) : null
}

/** Every page that can exist (bounded by the taxonomy files): the sitemap's candidate list. */
export function allLandingPages(): Array<{ kind: LandingKind; key: string; path: string }> {
  return [
    ...SPECIALTY_PARENTS.filter((p) => landingSpecialty(p.slug)).map((p) => ({ kind: 'specialty' as const, key: p.slug, path: specialtyPagePath(p.slug) })),
    ...Object.keys(SOCIETIES)
      .filter((c) => landingSociety(c))
      .map((c) => ({ kind: 'society' as const, key: c, path: societyPagePath(c) })),
  ]
}

/** The members-only directory view of the same subject (signed-in visitors go there). */
export function directoryHrefFor(kind: LandingKind, key: string): string {
  const base = `/conferences?${kind === 'specialty' ? 'specialty' : 'society'}=${encodeURIComponent(key)}`
  // The leadership-management page lists non-clinical events (owner decision 1); the directory hides them
  // unless ?nonclinical=1, so the same list needs the same switch.
  return kind === 'specialty' && key === 'leadership-management' ? `${base}&nonclinical=1` : base
}

// ---------------------------------------------------------------- data

/**
 * ok: `data` = at most landingShown(total) rows (the next ones); `total` = how many events the page subject has in the
 * window (the function's total_count). A function without total_count (before migration 20261214000020) -> total
 * = the rows it returned, and still only landingShown of them are kept.
 */
export type LandingResult = { status: 'ok'; data: LandingEvent[]; total: number } | { status: 'missing' } | { status: 'error' }

/** total_count from the first row; never below the rows kept; absent or malformed -> the number of rows returned. */
export function landingTotal(raw: unknown[], kept: number): number {
  const first = raw[0] as Record<string, unknown> | undefined
  const t = first && typeof first.total_count === 'number' && Number.isInteger(first.total_count) && first.total_count >= 0 ? first.total_count : null
  return Math.max(t ?? raw.length, kept)
}

let warnedMissing = false
/** Test hook. */
export function resetLandingWarnings() {
  warnedMissing = false
}

function argsFor(kind: LandingKind, key: string): Record<string, unknown> | null {
  if (kind === 'specialty') {
    if (!landingSpecialty(key)) return null
    return { p_kind: 'specialty', p_key: key, p_specialty_raw: expandSpecialtyFilter([key]) }
  }
  if (!landingSociety(key)) return null
  return { p_kind: 'society', p_key: key }
}

async function callLanding(supabase: RpcClient, args: Record<string, unknown>, range?: [number, number]): Promise<LandingResult> {
  try {
    const builder = supabase.rpc('landing_events', args)
    const { data, error } = await (range && builder.range ? builder.range(range[0], range[1]) : builder)
    if (!error) {
      if (!Array.isArray(data)) {
        console.error('[landing] landing_events returned a non-list')
        return { status: 'error' }
      }
      const rows = data.map(toLandingEvent).filter((r): r is LandingEvent => r !== null)
      const total = landingTotal(data, Math.min(rows.length, LANDING_MAX))
      return { status: 'ok', data: rows.slice(0, landingShown(total)), total }
    }
    if (error.code === 'PGRST202') {
      if (!warnedMissing) {
        warnedMissing = true
        console.warn('[landing] landing_events missing — public pages render empty and noindex')
      }
      return { status: 'missing' }
    }
    console.error('[landing] landing_events failed', error.code ?? 'unknown')
  } catch {
    console.error('[landing] landing_events threw')
  }
  return { status: 'error' }
}

/** Upcoming events for one page. Unknown slug/code -> ok with zero rows and no database call. */
export async function fetchLandingEvents(supabase: RpcClient, kind: LandingKind, key: string): Promise<LandingResult> {
  const args = argsFor(kind, key)
  if (!args) return { status: 'ok', data: [], total: 0 }
  return callLanding(supabase, args)
}

/** Per-request dedupe: generateMetadata and the page share one RPC when they share a client. */
export const fetchLandingEventsCached = cache(fetchLandingEvents)

/** Sitemap check: does the page have at least LANDING_INDEX_MIN upcoming events? Reads 3 rows at most. */
export async function landingHasMinimum(supabase: RpcClient, kind: LandingKind, key: string): Promise<'yes' | 'no' | 'missing' | 'error'> {
  const args = argsFor(kind, key)
  if (!args) return 'no'
  const r = await callLanding(supabase, args, [0, LANDING_INDEX_MIN - 1])
  if (r.status !== 'ok') return r.status
  // Same rule as the page's own robots (buildLandingModel: total >= LANDING_INDEX_MIN).
  return r.total >= LANDING_INDEX_MIN ? 'yes' : 'no'
}

/**
 * Homepage specialty tiles (ticket R-T4): a parent's count is the sum of the per-RAW-value counts that
 * home_preview().landing_specialties carries (counted with landing_events' row rules), over exactly the raw list
 * the specialty page passes to landing_events (expandSpecialtyFilter([slug])). Each event has one specialty
 * value, so the sum equals the page's total_count. Duplicate raw values are counted once.
 */
export function landingTileCounts(rawCounts: ReadonlyArray<{ specialty: string; count: number }>, slugs: readonly string[]): Record<string, number> {
  const byRaw = new Map<string, number>()
  for (const { specialty, count } of rawCounts) {
    if (typeof specialty === 'string' && Number.isFinite(count)) byRaw.set(specialty, (byRaw.get(specialty) ?? 0) + count)
  }
  const out: Record<string, number> = {}
  for (const slug of slugs) {
    let n = 0
    for (const raw of new Set(expandSpecialtyFilter([slug]))) n += byRaw.get(raw) ?? 0
    out[slug] = n
  }
  return out
}

// ---------------------------------------------------------------- presentation helpers (pure)

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

/** An event already running is listed under the current month; everything else under its start month. */
export function groupByMonth(events: LandingEvent[], today: string): Array<{ key: string; label: string; events: LandingEvent[] }> {
  const groups = new Map<string, LandingEvent[]>()
  for (const e of events) {
    const anchor = e.start_date < today ? today : e.start_date
    const key = anchor.slice(0, 7)
    const list = groups.get(key) ?? []
    list.push(e)
    groups.set(key, list)
  }
  return [...groups.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([key, list]) => ({
      key,
      label: `${MONTHS[Number(key.slice(5, 7)) - 1]} ${key.slice(0, 4)}`,
      events: [...list].sort((a, b) => a.start_date.localeCompare(b.start_date) || a.id - b.id),
    }))
}

function yearSpan(a: number, b: number): string {
  if (a === b) return String(a)
  const hi = String(b)
  return `${a}–${Math.floor(a / 100) === Math.floor(b / 100) ? hi.slice(2) : hi}`
}

/**
 * "2026–27" from the data: the first listed month (a running event counts as today) to the last start date.
 * No events, or only the first rows of a longer list (`complete` false): the window itself (today to
 * 12 months ahead), since the unseen events can start any time in it.
 */
export function yearsLabel(events: LandingEvent[], today: string, complete = true): string {
  const thisYear = Number(today.slice(0, 4))
  if (!events.length || !complete) return yearSpan(thisYear, thisYear + 1)
  let lo = Infinity
  let hi = -Infinity
  for (const e of events) {
    const y = Number((e.start_date < today ? today : e.start_date).slice(0, 4))
    lo = Math.min(lo, y)
    hi = Math.max(hi, y)
  }
  return yearSpan(lo, hi)
}

/**
 * Browser and search title of a society page: the full name first, because that is what people search for, with the short
 * code after it. Kept to "conferences and courses" so the name and the years both fit in a search result.
 */
export function societyTitle(named: string, years: string): string {
  return `${named} conferences and courses ${years}`
}

export function landingHeading(subject: string, years: string): string {
  return `${subject} conferences, courses and CPD events ${years}`
}

const TYPE_WORDS: Record<EventType, [string, string]> = {
  conference: ['conference', 'conferences'],
  course: ['course', 'courses'],
  workshop: ['workshop', 'workshops'],
  degree: ['degree programme', 'degree programmes'],
}

const plural = (n: number, one: string, many: string) => `${n.toLocaleString('en-GB')} ${n === 1 ? one : many}`

function listJoin(parts: string[]): string {
  if (parts.length <= 1) return parts[0] ?? ''
  return `${parts.slice(0, -1).join(', ')} and ${parts[parts.length - 1]}`
}

export interface LandingStats {
  total: number
  byType: Partial<Record<EventType | 'other', number>>
  online: number
  cities: number
  countries: number
  societies: number
}

export function landingStats(events: LandingEvent[]): LandingStats {
  const byType: LandingStats['byType'] = {}
  const cities = new Set<string>()
  const countries = new Set<string>()
  const societies = new Set<string>()
  let online = 0
  for (const e of events) {
    const t = e.event_type ?? 'other'
    byType[t] = (byType[t] ?? 0) + 1
    if (e.event_format === 'online') online++
    else {
      if (e.city) cities.add(e.city.toLowerCase())
      if (e.country) countries.add(e.country.toLowerCase())
    }
    if (e.society) societies.add(e.society)
  }
  return { total: events.length, byType, online, cities: cities.size, countries: countries.size, societies: societies.size }
}

/**
 * Short factual intro generated from the counts only (no fees, CPD or deadlines). `subject` reads
 * "in Oncology" or "from the Royal College of General Practitioners". `total` (default: the rows given) is the
 * subject's full count; when it is larger than the rows shown, the breakdown by type and place would describe
 * only the first rows, so the intro gives the total and says the next rows are listed.
 */
export function landingIntro(subject: string, stats: LandingStats, kind: LandingKind, total: number = stats.total): string {
  if (total === 0) return ''
  if (total > stats.total) {
    return `${SITE_NAME} lists ${plural(total, 'upcoming event', 'upcoming events')} ${subject} starting in the next 12 months. The next ${stats.total.toLocaleString('en-GB')} are listed below.`
  }
  const head = `${SITE_NAME} lists ${plural(stats.total, 'upcoming event', 'upcoming events')} ${subject} starting in the next 12 months`
  const types = (['conference', 'course', 'workshop', 'degree'] as EventType[])
    .filter((t) => stats.byType[t])
    .map((t) => plural(stats.byType[t]!, TYPE_WORDS[t][0], TYPE_WORDS[t][1]))
  const typed = types.length > 1 || (types.length === 1 && (stats.byType.other ?? 0) > 0) ? `: ${listJoin(types)}.` : '.'
  const sentences = [`${head}${typed}`]
  const inPerson = stats.total - stats.online
  if (inPerson === 0) {
    sentences.push(stats.total === 1 ? 'It is online.' : `All ${stats.total.toLocaleString('en-GB')} are online.`)
  } else if (stats.cities > 0) {
    const where = `${plural(stats.cities, 'city', 'cities')}${stats.countries > 1 ? ` across ${plural(stats.countries, 'country', 'countries')}` : ''}`
    sentences.push(`They take place in ${where}${stats.online ? `, and ${stats.online.toLocaleString('en-GB')} ${stats.online === 1 ? 'is' : 'are'} online` : ''}.`)
  } else if (stats.online) {
    sentences.push(`${stats.online.toLocaleString('en-GB')} ${stats.online === 1 ? 'is' : 'are'} online.`)
  }
  if (kind === 'specialty' && stats.societies > 1) sentences.push(`They come from ${stats.societies.toLocaleString('en-GB')} societies and organisers.`)
  return sentences.join(' ')
}

/** "Leeds, United Kingdom" / "Online" / "Leeds, United Kingdom and online" / "Location to be confirmed". */
export function placeLine(
  e: Pick<LandingEvent, 'city' | 'country' | 'event_format'> & Partial<Pick<LandingEvent, 'schedule_type' | 'location_count' | 'location_sample'>>
): string {
  if (e.event_format === 'online') return 'Online'
  // A course whose sessions run in several cities has no single place: "N locations · e.g. …".
  if (isMultiLocation(e) && e.location_count) return multiLocationLine(e.location_count, e.location_sample)
  if (e.schedule_type === 'local_centres' && e.location_count) return `Run at ${e.location_count.toLocaleString('en-GB')} local centres`
  const place = [e.city, e.country && e.country !== e.city ? e.country : null].filter(Boolean).join(', ')
  if (e.event_format === 'hybrid') return place ? `${place} and online` : 'Hybrid (in person and online)'
  return place || 'Location to be confirmed'
}

/**
 * schema.org ItemList of Events for the page: name, dates, location by format, url. No offers, no prices,
 * no organiser URLs (the anonymous rule).
 */
export function landingJsonLd(allEvents: LandingEvent[], opts: { name: string; pageUrl: string; siteUrl: string }): Record<string, unknown> {
  const site = opts.siteUrl.replace(/\/+$/, '')
  // An event whose own page carries a cancellation notice is not presented as a normal scheduled event.
  const events = allEvents.filter((e) => !e.may_be_cancelled)
  return {
    '@context': 'https://schema.org',
    '@type': 'ItemList',
    name: opts.name,
    url: opts.pageUrl,
    numberOfItems: events.length,
    itemListElement: events.map((e, i) => {
      const url = `${site}/conferences/${e.id}`
      const place =
        e.city || e.country
          ? {
              '@type': 'Place',
              name: e.city ?? e.country,
              address: {
                '@type': 'PostalAddress',
                ...(e.city ? { addressLocality: e.city } : {}),
                ...(e.country ? { addressCountry: e.country } : {}),
              },
            }
          : null
      const virtual = { '@type': 'VirtualLocation', url }
      const location = e.event_format === 'online' ? virtual : e.event_format === 'hybrid' ? (place ? [place, virtual] : virtual) : place
      return {
        '@type': 'ListItem',
        position: i + 1,
        item: {
          '@type': 'Event',
          name: e.conference_name,
          startDate: e.start_date,
          endDate: e.end_date ?? e.start_date,
          eventAttendanceMode:
            e.event_format === 'online'
              ? 'https://schema.org/OnlineEventAttendanceMode'
              : e.event_format === 'hybrid'
                ? 'https://schema.org/MixedEventAttendanceMode'
                : 'https://schema.org/OfflineEventAttendanceMode',
          ...(location ? { location } : {}),
          url,
        },
      }
    }),
  }
}

/** JSON for a <script type="application/ld+json">: every "<" escaped, so no scraped name can close the tag. */
export function jsonLdString(value: unknown): string {
  return JSON.stringify(value).replace(/</g, '\\u003c')
}

/** Society page subtitle: what kind of body it is. */
export const SOCIETY_KIND_LABEL: Record<SocietyInfo['kind'], string> = {
  'royal-college': 'Royal college',
  faculty: 'Faculty',
  specialist: 'Specialist society',
  international: 'International society',
  defence: 'Medical defence organisation',
  other: 'Organisation',
}

const COUNTRY_LABEL: Record<string, string> = { UK: 'United Kingdom', US: 'United States', EU: 'Europe', International: 'International' }

/** "Royal college · United Kingdom"; the country is left out when unknown. */
export function societySubtitle(info: SocietyInfo): string {
  const country = COUNTRY_LABEL[info.country] ?? (info.country && info.country !== 'Unknown' ? info.country : null)
  return [SOCIETY_KIND_LABEL[info.kind], country].filter(Boolean).join(' · ')
}

/** Shared page model for both routes: heading, intro, metadata copy, noindex, JSON-LD. Pure. */
export function buildLandingModel(input: {
  kind: LandingKind
  key: string
  /** H1 subject: the specialty label or the society short code. */
  subject: string
  /** Intro phrase: "in Oncology" / "from RCGP". */
  introSubject: string
  /** Words for the meta description: "Oncology" / "Royal College of General Practitioners (RCGP)". */
  describe: string
  /** The rows shown (at most landingShown(total)). */
  events: LandingEvent[]
  /** How many events the subject has in the window (the function's total_count); default: the rows given. */
  total?: number
  today: string
  siteUrl: string
}) {
  const path = input.kind === 'specialty' ? specialtyPagePath(input.key) : societyPagePath(input.key)
  const count = Math.max(input.total ?? input.events.length, input.events.length)
  const complete = count <= input.events.length
  const years = yearsLabel(input.events, input.today, complete)
  const heading = landingHeading(input.subject, years)
  const stats = landingStats(input.events)
  const intro = landingIntro(input.introSubject, stats, input.kind, count)
  // Owner's teaser (ticket R-T4): N = total − the rows listed, only when more exist than the page lists.
  const hidden = count - input.events.length
  const lead =
    count === 0
      ? `Upcoming ${input.describe} conferences, courses and CPD events on ${SITE_NAME}`
      : `${count.toLocaleString('en-GB')} upcoming ${input.describe} ${count === 1 ? 'event' : 'conferences, courses and CPD events'} in the next 12 months, with dates and places`
  const description = `${lead}. ${LANDING_CTA_TEXT}.`
  const pageUrl = `${input.siteUrl.replace(/\/+$/, '')}${path}`
  return {
    path,
    pageUrl,
    years,
    heading,
    intro,
    title: `${input.kind === 'society' ? societyTitle(input.describe, years) : heading} — ${SITE_NAME}`,
    description,
    index: count >= LANDING_INDEX_MIN,
    total: count,
    hidden,
    /** The sign-in card's sentence over the blurred rows; null when every event is listed. */
    moreText: hidden > 0 ? landingMoreText(hidden, input.subject) : null,
    // Only the rows shown on the page (at most LANDING_SHOWN) are described.
    jsonLd: input.events.some((e) => !e.may_be_cancelled) ? jsonLdString(landingJsonLd(input.events, { name: heading, pageUrl, siteUrl: input.siteUrl })) : null,
  }
}

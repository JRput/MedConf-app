// src/lib/preview.ts
//
// Typed wrappers for the three narrow, anonymous-callable database functions
// (supabase/migrations/20261024000001_access_gate_phase2.sql). After Phase 2b
// the anon role can no longer read the directory tables, so every anonymous
// surface (homepage, event teaser, sitemap) reads through these instead.
//
// Failure policy: only PGRST202 (function missing, the state before Phase 2a
// is applied) permits a fallback to direct reads. Any other error is reported
// as `error` and the caller must NOT fall back or cache an empty result:
// pages and the sitemap throw, so ISR keeps serving the last good copy and the
// event page shows Next's error boundary. Error logs carry the code only.

import { cache } from 'react'
import { LANDING_MAX } from '@/lib/landing-copy'
import type { PublicEventFields } from '@/lib/event-public'
import { parseIsoDate } from '@/lib/format'
import { SCHEDULE_TYPES, type ScheduleType } from '@/lib/courses/schedule'

/** Minimal client surface so tests can pass a stub. */
type RpcResponse = { data: unknown; error: { code?: string; message?: string } | null }
export interface RpcClient {
  rpc(
    fn: string,
    args?: Record<string, unknown>
  ): PromiseLike<RpcResponse> & { range?: (from: number, to: number) => PromiseLike<RpcResponse> }
}

export interface HomePreview {
  counts: {
    events: number
    societies: number
    /** Distinct RAW specialty strings — map to parents before showing. */
    specialties: number
    closing_soon: number
    this_month: number
    online_this_month: number
    /** Optional until the Phase 2a function that adds it is applied. */
    active_sources?: number
    /** `events` counts clinical events only; non-clinical ones are counted here (UX Brief A, migration 20261204000004). */
    non_clinical?: number
  }
  closing_soon: Array<{ id: number; name: string; society: string | null; days_left: number }>
  this_month: Array<{
    id: number
    name: string
    society: string | null
    start_date: string | null
    end_date: string | null
    /** Course-hub display fields (migration 20261205000005); absent on a database without it. */
    schedule_type?: ScheduleType | null
    location_count?: number | null
  }>
  specialties: Array<{ specialty: string; count: number }>
  societies: Array<{ society: string; count: number }>
  /**
   * Ticket R-T4 (migration 20261214000020): counts with the public landing pages' row rules (dated, not on-demand,
   * upcoming or running, starting within 12 months, clinical), per RAW specialty value and per society code — the
   * homepage tiles show these so a tile equals the total on the page it opens. Absent on an older database.
   */
  landing_specialties?: Array<{ specialty: string; count: number }>
  landing_societies?: Array<{ society: string; count: number }>
  /** The homepage globe's cities (migration 20261223000000): live, upcoming, not-online events per city, top 40. */
  cities?: Array<{ city: string; country: string | null; count: number }>
}

export type EventPreview = PublicEventFields

export interface SitemapEvent {
  id: number
  updated_at: string | null
}

/**
 * ok = data returned; missing = function not deployed (PGRST202, fallback
 * allowed); error = anything else (no fallback). Event lookups add not_found.
 */
export type PreviewResult<T> = { status: 'ok'; data: T } | { status: 'missing' } | { status: 'error' }
export type EventPreviewResult = PreviewResult<EventPreview> | { status: 'not_found' }

const warned = new Set<string>()

/** Test hook: forget which functions have already warned. */
export function resetPreviewWarnings() {
  warned.clear()
}

async function call(
  supabase: RpcClient,
  fn: string,
  args?: Record<string, unknown>,
  range?: [number, number]
): Promise<PreviewResult<unknown>> {
  try {
    const builder = supabase.rpc(fn, args)
    const { data, error } = await (range && builder.range ? builder.range(range[0], range[1]) : builder)
    if (!error) return { status: 'ok', data }
    if (error.code === 'PGRST202') {
      // TODO(access-gate): remove after Phase 2b is applied
      if (!warned.has(fn)) {
        warned.add(fn)
        console.warn(`[preview] ${fn} missing — falling back to direct reads`)
      }
      return { status: 'missing' }
    }
    console.error(`[preview] ${fn} failed`, error.code ?? 'unknown')
  } catch {
    console.error(`[preview] ${fn} threw`)
  }
  return { status: 'error' }
}

export async function fetchHomePreview(supabase: RpcClient): Promise<PreviewResult<HomePreview>> {
  const r = await call(supabase, 'home_preview')
  if (r.status !== 'ok') return r
  if (!r.data || typeof r.data !== 'object') return { status: 'error' }
  return { status: 'ok', data: r.data as HomePreview }
}

const EVENT_KEYS = [
  'id',
  'conference_name',
  'specialty',
  'event_type',
  'event_format',
  'is_flagship',
  'is_on_demand',
  'start_date',
  'end_date',
  'city',
  'region',
  'society',
  'schedule_type',
  'location_count',
  'location_sample',
  'description_excerpt',
  'may_be_cancelled',
  'country',
  'has_venue',
  'abstract_deadline',
  'abstract_opens',
  'abstract_opens_text',
] as const satisfies ReadonlyArray<keyof PublicEventFields>

/** Copy ONLY the public keys, so a function that over-returns cannot leak into the tree. */
export function toEventPreview(raw: unknown): EventPreview {
  const src = (raw ?? {}) as Record<string, unknown>
  const out: Record<string, unknown> = {}
  for (const k of EVENT_KEYS) out[k] = src[k] ?? null
  out.id = src.id
  out.is_flagship = src.is_flagship === true
  out.is_on_demand = src.is_on_demand === true
  // Cancellation-notice flag (migration 20261213000006): strictly boolean; absent (older function) → false.
  out.may_be_cancelled = src.may_be_cancelled === true
  // Added by migration 20261231000001; absent (older function) -> no venue line, no abstract dates.
  out.has_venue = src.has_venue === true
  for (const k of ['abstract_deadline', 'abstract_opens'] as const) {
    const day = typeof src[k] === 'string' ? (src[k] as string).slice(0, 10) : ''
    out[k] = parseIsoDate(day) ? day : null
  }
  out.abstract_opens_text = typeof src.abstract_opens_text === 'string' ? src.abstract_opens_text.trim().slice(0, 200) || null : null
  // Course-hub display fields: validate shapes, and carry towns only for ordinary multi-session courses.
  const st = SCHEDULE_TYPES.includes(src.schedule_type as ScheduleType) ? (src.schedule_type as ScheduleType) : null
  out.schedule_type = st
  out.location_count = typeof src.location_count === 'number' && Number.isFinite(src.location_count) ? src.location_count : null
  out.location_sample =
    st === 'sessions' && Array.isArray(src.location_sample)
      ? src.location_sample.filter((t): t is string => typeof t === 'string').slice(0, 3)
      : null
  return out as unknown as EventPreview
}

async function eventPreviewImpl(supabase: RpcClient, id: number): Promise<EventPreviewResult> {
  const r = await call(supabase, 'event_preview', { p_id: id })
  if (r.status !== 'ok') return r
  if (r.data === null || r.data === undefined) return { status: 'not_found' }
  if (typeof r.data !== 'object') return { status: 'error' }
  return { status: 'ok', data: toEventPreview(r.data) }
}

/**
 * `cache()` dedupes per server request when called with the same client and id
 * (generateMetadata and the page share one RPC if they share a client). Outside
 * a React server render it is a plain pass-through.
 */
export const fetchEventPreview = cache(eventPreviewImpl)

export interface PublicDeadline {
  id: number
  conference_name: string
  specialty: string | null
  society: string | null
  start_date: string | null
  end_date: string | null
  city: string | null
  country: string | null
  event_format: string | null
  abstract_deadline: string
}

/** Copy only the public keys; null for a row without a usable id, name or deadline. */
export function toPublicDeadline(raw: unknown): PublicDeadline | null {
  const src = (raw ?? {}) as Record<string, unknown>
  const text = (k: string) => (typeof src[k] === 'string' && (src[k] as string).trim() ? (src[k] as string).trim() : null)
  const day = (k: string) => {
    const d = text(k)?.slice(0, 10) ?? null
    return d && parseIsoDate(d) ? d : null
  }
  const name = text('conference_name')
  const deadline = day('abstract_deadline')
  if (typeof src.id !== 'number' || !name || !deadline) return null
  return {
    id: src.id,
    conference_name: name,
    specialty: text('specialty'),
    society: text('society'),
    start_date: day('start_date'),
    end_date: day('end_date'),
    city: text('city'),
    country: text('country'),
    event_format: text('event_format'),
    abstract_deadline: deadline,
  }
}

/** The next open calls for abstracts (10 to 20 of them, soonest first) and how many there are. */
export async function fetchPublicDeadlines(supabase: RpcClient): Promise<PreviewResult<{ rows: PublicDeadline[]; total: number }>> {
  const r = await call(supabase, 'public_abstract_deadlines')
  if (r.status !== 'ok') return r
  if (!Array.isArray(r.data)) return { status: 'error' }
  const rows = r.data.map(toPublicDeadline).filter((x): x is PublicDeadline => x !== null).slice(0, LANDING_MAX)
  const count = (r.data[0] as { total_count?: unknown } | undefined)?.total_count
  return { status: 'ok', data: { rows, total: Math.max(typeof count === 'number' ? count : 0, rows.length) } }
}

const SITEMAP_PAGE = 1000
const SITEMAP_MAX_PAGES = 10

/**
 * PostgREST caps a set-returning function at 1000 rows per response, so page
 * through with Range. Any failure (including on a later page) is reported as a
 * whole; a partial list is never returned.
 */
export async function fetchSitemapEvents(supabase: RpcClient): Promise<PreviewResult<SitemapEvent[]>> {
  const rows: SitemapEvent[] = []
  for (let page = 0; page < SITEMAP_MAX_PAGES; page++) {
    const from = page * SITEMAP_PAGE
    const r = await call(supabase, 'sitemap_events', undefined, [from, from + SITEMAP_PAGE - 1])
    if (r.status !== 'ok') return r
    if (!Array.isArray(r.data)) return { status: 'error' }
    rows.push(...(r.data as SitemapEvent[]))
    if (r.data.length < SITEMAP_PAGE) break
  }
  return { status: 'ok', data: rows }
}

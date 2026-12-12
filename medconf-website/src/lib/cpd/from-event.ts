// Brief D §1 "Logging an event as attended": turn an event into a CPD log entry, and the pure rules that decide
// where the "I attended" prompts appear. Writes go through the signed-in user's own client (RLS: owner-only rows).

import type { SupabaseClient } from '@supabase/supabase-js'
import type { Conference } from '@/lib/types'
import { CPD_LIMITS, type CpdEntry, type CpdEntryInput, type CpdEventType, type CpdFormat } from './types'

/** The fields of an event the log needs. A full `Conference` satisfies it; `sourceFromAttendable` adapts RPC rows. */
export interface AttendSource {
  id: number
  conference_name: string
  organiser_name?: string | null
  start_date: string | null
  end_date: string | null
  venue_name?: string | null
  city: string | null
  country?: string | null
  event_format: Conference['event_format']
  event_type: Conference['event_type'] | string
  specialty: string | null
  cpd_points: number | null
  is_on_demand?: boolean
}

const clip = (s: string | null | undefined, max: number): string | null => {
  const t = s?.trim()
  return t ? t.slice(0, max) : null
}

/** Level 2 decision: degree and anything unknown -> 'other'; on-demand recordings -> 'webinar'. */
export function cpdEventType(type: string | null | undefined, isOnDemand = false): CpdEventType {
  if (isOnDemand) return 'webinar'
  if (type === 'conference' || type === 'course' || type === 'workshop') return type
  return 'other'
}

/** "Venue, City"; the country only when neither venue nor city is known; online events read "Online". */
function locationFor(conf: AttendSource): string | null {
  if (conf.event_format === 'online') return 'Online'
  const parts = [conf.venue_name, conf.city].map((p) => p?.trim()).filter((p): p is string => !!p)
  const joined = parts.filter((p, i) => parts.findIndex((q) => q.toLowerCase() === p.toLowerCase()) === i).join(', ')
  return clip(joined, CPD_LIMITS.location) ?? clip(conf.country, CPD_LIMITS.location)
}

/**
 * The snapshot stored in cpd_entries (so the record survives the event being edited or removed).
 * Organiser = the event's own organiser name, else the listing society.
 * Points: only a positive published figure is confirmed; otherwise the user is asked later (needs_input).
 */
export function snapshotFromConference(conf: AttendSource, society?: string | null): CpdEntryInput {
  const start = conf.start_date ?? ''
  const end = conf.end_date && conf.end_date >= start ? conf.end_date : null
  const hasPoints = typeof conf.cpd_points === 'number' && conf.cpd_points > 0
  return {
    conference_id: conf.id,
    title: clip(conf.conference_name, CPD_LIMITS.title) ?? 'Untitled event',
    organiser: clip(conf.organiser_name, CPD_LIMITS.organiser) ?? clip(society, CPD_LIMITS.organiser),
    start_date: start,
    end_date: end,
    location: locationFor(conf),
    format: (conf.event_format as CpdFormat | null) ?? null,
    event_type: cpdEventType(conf.event_type, conf.is_on_demand),
    specialty: clip(conf.specialty, CPD_LIMITS.specialty),
    cpd_points: hasPoints ? Math.min(conf.cpd_points as number, CPD_LIMITS.maxPoints) : null,
    points_source: hasPoints ? 'event' : null,
    points_status: hasPoints ? 'confirmed' : 'needs_input',
    cpd_category: null,
    reflection: null,
    certificate_note: null,
  }
}

// ---- the caller's started saved events, archived ones included (public.my_attendable_events) -----------------------

/**
 * One row of public.my_attendable_events(p_days) (migration 20261213000001). The nightly archive hides an event from
 * the directory and from the conferences RLS once it has ended, so the "Did you attend?" prompts read this bounded
 * SECURITY DEFINER function instead: the signed-in user's own saved events, started, not on-demand, ended within
 * p_days (default 365, max 730), at most 500 rows, newest end first. Snapshot columns only — never a fee.
 */
export interface AttendableRow {
  id: number
  conference_name: string
  start_date: string
  end_date: string | null
  venue_name: string | null
  city: string | null
  country: string | null
  event_format: Conference['event_format']
  event_type: string | null
  specialty: string | null
  cpd_points: number | null
  organiser_name: string | null
  /** scraper_sources.society short code (organiser fallback). */
  society: string | null
  /** TRUE once the nightly archive has taken it off the directory: the event page no longer opens. */
  archived: boolean
}

/** What the /saved list and the dashboard card render, plus the row it was made from (for the snapshot). */
export interface AttendableEvent {
  id: number
  name: string
  /** The event page, or null when the event is archived (its page answers 404). */
  href: string | null
  startDate: string
  endDate: string | null
  isOnDemand: false
  row: AttendableRow
}

export const ATTENDABLE_DAYS = 365

export function attendableFromRow(row: AttendableRow): AttendableEvent {
  return {
    id: row.id,
    name: row.conference_name,
    href: row.archived ? null : `/conferences/${row.id}`,
    startDate: row.start_date,
    endDate: row.end_date,
    isOnDemand: false,
    row,
  }
}

/** The snapshot source for addAttended, built from the RPC row (works for archived events too). */
export function sourceFromAttendable(row: AttendableRow): AttendSource & { society: string | null } {
  return {
    id: row.id,
    conference_name: row.conference_name,
    organiser_name: row.organiser_name,
    society: row.society,
    start_date: row.start_date,
    end_date: row.end_date,
    venue_name: row.venue_name,
    city: row.city,
    country: row.country,
    event_format: row.event_format,
    event_type: row.event_type ?? 'conference',
    specialty: row.specialty,
    cpd_points: row.cpd_points,
    is_on_demand: false,
  }
}

interface RpcClient {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  rpc: (fn: string, args?: Record<string, unknown>) => any
}

/** The signed-in user's attendable events (throws on error so the caller hides the prompts rather than showing none-as-truth). */
export async function fetchAttendable(supabase: RpcClient, days = ATTENDABLE_DAYS): Promise<AttendableEvent[]> {
  const { data, error } = await supabase.rpc('my_attendable_events', { p_days: days })
  if (error) throw error
  return ((data ?? []) as AttendableRow[]).filter((r) => r && typeof r.id === 'number' && !!r.start_date).map(attendableFromRow)
}

// ---- pure rules --------------------------------------------------------------------------------

/** D3: the prompt only exists once the event has started. On-demand rows (start_date = access deadline) and undated rows never qualify. */
export function canLogAttendance(conf: { start_date: string | null; is_on_demand?: boolean }, today: string): boolean {
  return !!conf.start_date && !conf.is_on_demand && conf.start_date <= today
}

export type AttendStatus = 'pending' | 'logged'

/** The fields the prompt rules read (an AttendableEvent, or any list row with the same names). */
export interface AttendCandidate {
  id: number
  startDate: string | null
  endDate: string | null
  isOnDemand?: boolean
}

/** /saved: past saved events that are logged ('logged') or still open to a prompt ('pending'); dismissed ones are hidden. */
export function attendRows<T extends AttendCandidate>(events: T[], logged: Set<number>, dismissed: Set<number>, today: string) {
  const rows: { event: T; status: AttendStatus }[] = []
  for (const event of events) {
    if (!canLogAttendance({ start_date: event.startDate, is_on_demand: event.isOnDemand }, today)) continue
    if (logged.has(event.id)) rows.push({ event, status: 'logged' })
    else if (!dismissed.has(event.id)) rows.push({ event, status: 'pending' })
  }
  return rows
}

function shiftDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + days)
  return d.toISOString().slice(0, 10)
}

/** Dashboard "Log your CPD": saved events that ended in the last `windowDays` days, not logged, not dismissed (newest first, max `max`). */
export function dashboardLogPrompts<T extends AttendCandidate>(events: T[], logged: Set<number>, dismissed: Set<number>, today: string, windowDays = 60, max = 5) {
  const from = shiftDays(today, -windowDays)
  return events
    .filter((e) => {
      if (e.isOnDemand || !e.startDate) return false
      const end = e.endDate ?? e.startDate
      return end < today && end >= from && !logged.has(e.id) && !dismissed.has(e.id)
    })
    .sort((a, b) => (b.endDate ?? b.startDate ?? '').localeCompare(a.endDate ?? a.startDate ?? ''))
    .slice(0, max)
}

// ---- database ----------------------------------------------------------------------------------

const UNIQUE_VIOLATION = '23505'

/**
 * Add the event to the signed-in user's CPD log. One row per (user, event): if it is already logged the existing
 * entry comes back with created=false — never a duplicate (also when two tabs race: the unique violation is re-read).
 */
export async function addAttended(
  supabase: SupabaseClient,
  conf: AttendSource,
  society?: string | null
): Promise<{ entry: CpdEntry; created: boolean }> {
  const existing = await supabase.from('cpd_entries').select('*').eq('conference_id', conf.id).maybeSingle()
  if (existing.error) throw existing.error
  if (existing.data) return { entry: existing.data as CpdEntry, created: false }

  const input = snapshotFromConference(conf, society)
  if (!input.start_date) throw new Error('This event has no date, so it cannot be logged.')
  const inserted = await supabase.from('cpd_entries').insert(input).select('*').single()
  if (inserted.error) {
    if (inserted.error.code === UNIQUE_VIOLATION) {
      const again = await supabase.from('cpd_entries').select('*').eq('conference_id', conf.id).single()
      if (again.error) throw again.error
      return { entry: again.data as CpdEntry, created: false }
    }
    throw inserted.error
  }
  return { entry: inserted.data as CpdEntry, created: true }
}

/** "Dismiss" on a Did-you-attend prompt (remembered per user and event). Dismissing twice is fine. */
export async function dismissAttendPrompt(supabase: SupabaseClient, conferenceId: number): Promise<void> {
  const { error } = await supabase.from('cpd_prompt_dismissals').insert({ conference_id: conferenceId })
  if (error && error.code !== UNIQUE_VIOLATION) throw error
}

/** The event ids the signed-in user has logged and the ones whose prompt they dismissed. */
export async function loggedAndDismissed(supabase: SupabaseClient): Promise<{ logged: Set<number>; dismissed: Set<number> }> {
  const [l, d] = await Promise.all([
    supabase.from('cpd_entries').select('conference_id').not('conference_id', 'is', null),
    supabase.from('cpd_prompt_dismissals').select('conference_id'),
  ])
  if (l.error) throw l.error
  if (d.error) throw d.error
  const ids = (rows: unknown) => new Set(((rows ?? []) as { conference_id: number | null }[]).map((r) => r.conference_id).filter((x): x is number => typeof x === 'number'))
  return { logged: ids(l.data), dismissed: ids(d.data) }
}

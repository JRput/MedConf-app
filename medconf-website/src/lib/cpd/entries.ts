// Brief D — CPD entries: form validation, points rules, grouping and the Supabase calls the /cpd page makes.
// Pure helpers first (unit-tested); the database functions take any client with `from()` so tests can fake it.
import {
  CPD_CATEGORIES, CPD_EVENT_TYPES, CPD_FORMATS, CPD_LIMITS,
  type CpdCategory, type CpdEntry, type CpdEntryInput, type CpdEventType, type CpdFormat,
} from './types'

export interface CpdFormValues {
  title: string
  organiser: string
  start_date: string
  end_date: string
  location: string
  format: CpdFormat | ''
  event_type: CpdEventType | ''
  /** Text from the number input; '' = not entered. */
  points: string
  cpd_category: CpdCategory | ''
  certificate_note: string
  reflection: string
}

export type CpdFormErrors = Partial<Record<keyof CpdFormValues, string>>

export function emptyForm(startDate = ''): CpdFormValues {
  return { title: '', organiser: '', start_date: startDate, end_date: '', location: '', format: '', event_type: '', points: '', cpd_category: '', certificate_note: '', reflection: '' }
}

export function formFromEntry(e: CpdEntry): CpdFormValues {
  return {
    title: e.title,
    organiser: e.organiser ?? '',
    start_date: e.start_date,
    end_date: e.end_date ?? '',
    location: e.location ?? '',
    format: e.format ?? '',
    event_type: e.event_type ?? '',
    points: e.cpd_points == null ? '' : String(Number(e.cpd_points)),
    cpd_category: e.cpd_category ?? '',
    certificate_note: e.certificate_note ?? '',
    reflection: e.reflection ?? '',
  }
}

/** '' -> null (not entered); a number with at most one decimal place in 0..999.9 -> that number; anything else -> 'invalid'. */
export function parsePoints(text: string): number | null | 'invalid' {
  const t = text.trim().replace(',', '.')
  if (t === '') return null
  if (!/^\d{1,3}(\.\d)?$/.test(t)) return 'invalid'
  const n = Number(t)
  return n >= 0 && n <= CPD_LIMITS.maxPoints ? n : 'invalid'
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/
function isRealDate(s: string): boolean {
  if (!ISO_DATE.test(s)) return false
  const d = new Date(`${s}T00:00:00Z`)
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === s
}

export function validateCpdForm(v: CpdFormValues): CpdFormErrors {
  const errors: CpdFormErrors = {}
  if (!v.title.trim()) errors.title = 'Enter the event title.'
  else if (v.title.trim().length > CPD_LIMITS.title) errors.title = `Keep the title under ${CPD_LIMITS.title} characters.`
  if (!v.start_date) errors.start_date = 'Enter the start date.'
  else if (!isRealDate(v.start_date)) errors.start_date = 'Enter a valid start date.'
  if (v.end_date) {
    if (!isRealDate(v.end_date)) errors.end_date = 'Enter a valid end date.'
    else if (!errors.start_date && v.end_date < v.start_date) errors.end_date = 'The end date cannot be before the start date.'
  }
  if (v.organiser.trim().length > CPD_LIMITS.organiser) errors.organiser = `Keep this under ${CPD_LIMITS.organiser} characters.`
  if (v.location.trim().length > CPD_LIMITS.location) errors.location = `Keep this under ${CPD_LIMITS.location} characters.`
  if (parsePoints(v.points) === 'invalid') errors.points = 'Enter points between 0 and 999.9, to one decimal place (for example 1.5).'
  if (v.certificate_note.length > CPD_LIMITS.certificateNote) errors.certificate_note = `Keep this under ${CPD_LIMITS.certificateNote} characters.`
  if (v.reflection.length > CPD_LIMITS.reflection) errors.reflection = `Keep your reflection under ${CPD_LIMITS.reflection.toLocaleString('en-GB')} characters.`
  if (v.format && !(CPD_FORMATS as readonly string[]).includes(v.format)) errors.format = 'Choose a format from the list.'
  if (v.event_type && !(CPD_EVENT_TYPES as readonly string[]).includes(v.event_type)) errors.event_type = 'Choose a type from the list.'
  if (v.cpd_category && !(CPD_CATEGORIES as readonly string[]).includes(v.cpd_category)) errors.cpd_category = 'Choose a category from the list.'
  return errors
}

const orNull = (s: string): string | null => (s.trim() === '' ? null : s.trim())

/** The points columns for a user-entered value. Clearing the box returns the entry to "needs points". */
export function pointsPatch(text: string): Pick<CpdEntryInput, 'cpd_points' | 'points_source' | 'points_status'> {
  const n = parsePoints(text)
  if (n === null || n === 'invalid') return { cpd_points: null, points_source: null, points_status: 'needs_input' }
  return { cpd_points: n, points_source: 'user', points_status: 'confirmed' }
}

/** A new entry for an event that is not on MedConf: no conference link, no specialty snapshot. Values must have passed validateCpdForm. */
export function buildManualEntry(v: CpdFormValues): CpdEntryInput {
  return {
    conference_id: null,
    title: v.title.trim(),
    organiser: orNull(v.organiser),
    start_date: v.start_date,
    end_date: orNull(v.end_date),
    location: orNull(v.location),
    format: v.format || null,
    event_type: v.event_type || null,
    specialty: null,
    cpd_category: v.cpd_category || null,
    certificate_note: orNull(v.certificate_note),
    reflection: v.reflection.trim() === '' ? null : v.reflection,
    ...pointsPatch(v.points),
  }
}

/**
 * Columns to update for an edit. Points are touched only when the value
 * changed: entering/changing them sets points_source 'user' and confirms the
 * entry (including event-sourced points the user overrides); clearing them
 * sets needs_input (the table forbids confirmed without a number).
 */
export function buildEditPatch(entry: CpdEntry, v: CpdFormValues): Partial<CpdEntryInput> {
  const patch: Partial<CpdEntryInput> = {
    title: v.title.trim(),
    organiser: orNull(v.organiser),
    start_date: v.start_date,
    end_date: orNull(v.end_date),
    location: orNull(v.location),
    format: v.format || null,
    event_type: v.event_type || null,
    cpd_category: v.cpd_category || null,
    certificate_note: orNull(v.certificate_note),
  }
  const before = entry.cpd_points == null ? '' : String(Number(entry.cpd_points))
  if (v.points.trim().replace(',', '.') !== before) Object.assign(patch, pointsPatch(v.points))
  return patch
}

export interface CpdMonthGroup {
  /** YYYY-MM */
  key: string
  /** "March 2027" */
  label: string
  entries: CpdEntry[]
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

/** Newest month first; within a month, newest start date first. */
export function groupByMonth(entries: CpdEntry[]): CpdMonthGroup[] {
  const sorted = [...entries].sort((a, b) => b.start_date.localeCompare(a.start_date) || a.title.localeCompare(b.title))
  const groups: CpdMonthGroup[] = []
  for (const e of sorted) {
    const key = e.start_date.slice(0, 7)
    let g = groups[groups.length - 1]
    if (!g || g.key !== key) {
      g = { key, label: `${MONTHS[Number(key.slice(5, 7)) - 1] ?? ''} ${key.slice(0, 4)}`, entries: [] }
      groups.push(g)
    }
    g.entries.push(e)
  }
  return groups
}

/** "12 Mar 2027" or "12–14 Mar 2027" / "30 Mar – 2 Apr 2027". */
export function formatEntryDates(start: string, end: string | null): string {
  const fmt = (d: string, withYear: boolean) =>
    `${Number(d.slice(8, 10))} ${MONTHS[Number(d.slice(5, 7)) - 1].slice(0, 3)}${withYear ? ` ${d.slice(0, 4)}` : ''}`
  if (!end || end === start) return fmt(start, true)
  if (start.slice(0, 7) === end.slice(0, 7)) return `${Number(start.slice(8, 10))}–${fmt(end, true)}`
  if (start.slice(0, 4) === end.slice(0, 4)) return `${fmt(start, false)} – ${fmt(end, true)}`
  return `${fmt(start, true)} – ${fmt(end, true)}`
}

// ---- Supabase calls (RLS scopes every query to the signed-in user) ----

export interface CpdDb {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  from: (table: string) => any
}

export interface DbResult<T = undefined> {
  ok: boolean
  data?: T
}

export const ENTRY_COLUMNS =
  'id, user_id, conference_id, title, organiser, start_date, end_date, location, format, event_type, specialty, cpd_points, points_source, points_status, cpd_category, reflection, certificate_note, created_at, updated_at'

export async function fetchEntries(db: CpdDb): Promise<DbResult<CpdEntry[]>> {
  try {
    const { data, error } = await db.from('cpd_entries').select(ENTRY_COLUMNS).order('start_date', { ascending: false }).limit(5000)
    if (error) return { ok: false }
    return { ok: true, data: (data ?? []) as CpdEntry[] }
  } catch {
    return { ok: false }
  }
}

export async function insertEntry(db: CpdDb, input: CpdEntryInput): Promise<DbResult<CpdEntry>> {
  try {
    const { data, error } = await db.from('cpd_entries').insert(input).select(ENTRY_COLUMNS).single()
    if (error || !data) return { ok: false }
    return { ok: true, data: data as CpdEntry }
  } catch {
    return { ok: false }
  }
}

export async function updateEntry(db: CpdDb, id: string, patch: Partial<CpdEntryInput>): Promise<DbResult<CpdEntry>> {
  try {
    const { data, error } = await db.from('cpd_entries').update(patch).eq('id', id).select(ENTRY_COLUMNS).single()
    if (error || !data) return { ok: false }
    return { ok: true, data: data as CpdEntry }
  } catch {
    return { ok: false }
  }
}

export async function deleteEntry(db: CpdDb, id: string): Promise<DbResult> {
  try {
    const { error } = await db.from('cpd_entries').delete().eq('id', id)
    return { ok: !error }
  } catch {
    return { ok: false }
  }
}

export interface CpdProfile {
  startMonth: number | null
  fullName: string | null
}

export async function fetchCpdProfile(db: CpdDb, userId: string): Promise<DbResult<CpdProfile>> {
  try {
    const { data, error } = await db.from('user_profiles').select('cpd_year_start_month, full_name').eq('id', userId).maybeSingle()
    if (error) return { ok: false }
    return { ok: true, data: { startMonth: data?.cpd_year_start_month ?? null, fullName: data?.full_name ?? null } }
  } catch {
    return { ok: false }
  }
}

export async function saveYearStartMonth(db: CpdDb, userId: string, month: number): Promise<DbResult> {
  try {
    const { error } = await db.from('user_profiles').update({ cpd_year_start_month: month }).eq('id', userId)
    return { ok: !error }
  } catch {
    return { ok: false }
  }
}

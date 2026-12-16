// src/lib/admin/flags.ts
// Admin event flags (2026-12-15): the owner flags an event whose stored details look wrong, ticks what is wrong
// and adds a note. Flags are reviewed per source and the source's scraping is fixed. Table `event_flags` and the
// read function `admin_event_flags(p_status)` (migration 20261215000000_event_flags.sql) are admin-only.
// Since 2026-12-16 a flag can also point at a whole society (migration 20261216000000_event_flags_society.sql).
// FLAG_FIELDS must stay equal to the CHECK list in that migration (a test parses it).

export const FLAG_FIELDS = [
  'title',
  'description',
  'dates',
  'venue',
  'format',
  'pricing',
  'abstracts',
  'cpd',
  'links',
  'specialty',
  'other',
] as const
export type FlagField = (typeof FLAG_FIELDS)[number]

export const FLAG_FIELD_LABEL: Record<FlagField, string> = {
  title: 'Title',
  description: 'Description',
  dates: 'Dates',
  venue: 'Venue / location',
  format: 'Format (online / in person)',
  pricing: 'Pricing',
  abstracts: 'Abstracts / call for papers',
  cpd: 'CPD points',
  links: 'Links (booking / organiser)',
  specialty: 'Specialty',
  other: 'Something else',
}

export type FlagStatus = 'open' | 'fixed' | 'dismissed'
export const FLAG_STATUSES: FlagStatus[] = ['open', 'fixed', 'dismissed']
export const FLAG_STATUS_LABEL: Record<FlagStatus, string> = { open: 'Open', fixed: 'Fixed', dismissed: 'Dismissed' }

export const NOTE_MAX = 2000

export type FlagKind = 'event' | 'society'

export interface EventFlag {
  id: number
  kind: FlagKind
  /** null for a whole-society flag */
  conferenceId: number | null
  /** society short code of a whole-society flag (null for an event flag) */
  flagSociety: string | null
  /** for a society flag: the scraped sources it covers, "id name" */
  societySources: string[]
  fields: FlagField[]
  note: string | null
  status: FlagStatus
  resolutionNote: string | null
  createdAt: string
  resolvedAt: string | null
  conferenceName: string
  startDate: string | null
  archived: boolean
  sourceUrl: string | null
  sourceId: number | null
  sourceName: string | null
  society: string | null
}

export interface FlagDraft {
  fields: FlagField[]
  note: string
}

/** Problems with a draft, or null when it can be saved. 'other' needs a note so the review knows what to look at. */
export function flagDraftError(d: FlagDraft): string | null {
  if (d.fields.length === 0) return 'Tick at least one thing that is wrong.'
  if (d.note.length > NOTE_MAX) return `Keep the note under ${NOTE_MAX} characters.`
  if (d.fields.includes('other') && d.note.trim().length === 0) return 'Say what else is wrong in the note.'
  return null
}

/** What a flag points at: one event, or a whole society (scraper_sources.society short code). */
export type FlagTarget = { kind: 'event'; conferenceId: number } | { kind: 'society'; society: string }

/** The row to insert: fields in canonical order, deduplicated; blank note -> null. Exactly one target column is set. */
export function flagInsertRow(target: FlagTarget, d: FlagDraft) {
  const set = new Set(d.fields)
  return {
    conference_id: target.kind === 'event' ? target.conferenceId : null,
    society: target.kind === 'society' ? target.society : null,
    fields: FLAG_FIELDS.filter((f) => set.has(f)),
    note: d.note.trim() || null,
  }
}

/** Society codes that cannot be flagged as a whole: they are not scraped sources. */
export const UNFLAGGABLE_SOCIETIES = new Set(['Community'])
export const canFlagSociety = (code: string | null | undefined): code is string =>
  !!code && !UNFLAGGABLE_SOCIETIES.has(code)

/** The update that moves a flag to a status (resolved_at is required exactly when the flag is not open). */
export function flagStatusPatch(status: FlagStatus, resolutionNote: string | null, now: Date = new Date()) {
  return {
    status,
    resolved_at: status === 'open' ? null : now.toISOString(),
    resolution_note: status === 'open' ? null : resolutionNote?.trim() || null,
  }
}

const isStatus = (v: unknown): v is FlagStatus => v === 'open' || v === 'fixed' || v === 'dismissed'
const isField = (v: unknown): v is FlagField => typeof v === 'string' && (FLAG_FIELDS as readonly string[]).includes(v)
const str = (v: unknown): string | null => (typeof v === 'string' && v.length > 0 ? v : null)
const int = (v: unknown): number | null => (typeof v === 'number' && Number.isInteger(v) ? v : typeof v === 'string' && /^\d+$/.test(v) ? Number(v) : null)

/** Rows of admin_event_flags(); malformed rows are dropped, never thrown on. */
export function parseFlags(data: unknown): EventFlag[] {
  if (!Array.isArray(data)) return []
  const out: EventFlag[] = []
  for (const r of data) {
    if (!r || typeof r !== 'object') continue
    const o = r as Record<string, unknown>
    const id = int(o.id)
    const conferenceId = int(o.conference_id)
    const flagSociety = str(o.flag_society)
    const kind: FlagKind = o.kind === 'society' || (conferenceId === null && flagSociety) ? 'society' : 'event'
    if (id === null || !isStatus(o.status)) continue
    if (kind === 'event' ? conferenceId === null : flagSociety === null) continue
    out.push({
      id,
      kind,
      conferenceId: kind === 'event' ? conferenceId : null,
      flagSociety: kind === 'society' ? flagSociety : null,
      societySources: Array.isArray(o.society_sources) ? o.society_sources.filter((x): x is string => typeof x === 'string') : [],
      fields: Array.isArray(o.fields) ? o.fields.filter(isField) : [],
      note: str(o.note),
      status: o.status,
      resolutionNote: str(o.resolution_note),
      createdAt: str(o.created_at) ?? '',
      resolvedAt: str(o.resolved_at),
      conferenceName: str(o.conference_name) ?? (kind === 'society' ? `Whole society: ${flagSociety}` : `Event ${conferenceId}`),
      startDate: str(o.start_date),
      archived: o.archived === true,
      sourceUrl: str(o.source_url),
      sourceId: int(o.source_id),
      sourceName: str(o.source_name),
      society: str(o.society),
    })
  }
  return out
}

export interface FlagGroup {
  /** society short code, or null when the event's source has none */
  society: string | null
  /** display label: the society code, else the source name */
  label: string
  /** whole-society flags first */
  societyFlags: EventFlag[]
  eventFlags: EventFlag[]
  /** source names seen in this group's event flags, plus the sources its society flags cover */
  sources: string[]
  /** field -> number of flags in this group (event and society) that name it */
  fieldCounts: Partial<Record<FlagField, number>>
}

/** Flags grouped by society: most flags first, then label; inside a group newest first. */
export function groupFlags(flags: EventFlag[]): FlagGroup[] {
  const byKey = new Map<string, FlagGroup>()
  for (const f of flags) {
    const key = f.society ?? (f.sourceId !== null ? `source:${f.sourceId}` : 'none')
    let g = byKey.get(key)
    if (!g) {
      g = { society: f.society, label: f.society ?? f.sourceName ?? 'Unknown source', societyFlags: [], eventFlags: [], sources: [], fieldCounts: {} }
      byKey.set(key, g)
    }
    ;(f.kind === 'society' ? g.societyFlags : g.eventFlags).push(f)
    const names = f.kind === 'society' ? f.societySources : f.sourceName ? [`${f.sourceId ?? ''} ${f.sourceName}`.trim()] : []
    for (const n of names) {
      const id = n.split(' ')[0]
      // one entry per source id (a society flag and an event flag name the same source)
      const at = g.sources.findIndex((x) => x.split(' ')[0] === id)
      if (at === -1) g.sources.push(n)
    }
    for (const field of f.fields) g.fieldCounts[field] = (g.fieldCounts[field] ?? 0) + 1
  }
  const groups = [...byKey.values()]
  const newest = (a: EventFlag, b: EventFlag) => b.createdAt.localeCompare(a.createdAt)
  for (const g of groups) {
    g.societyFlags.sort(newest)
    g.eventFlags.sort(newest)
    g.sources.sort((a, b) => (parseInt(a, 10) || 0) - (parseInt(b, 10) || 0))
  }
  const size = (g: FlagGroup) => g.societyFlags.length + g.eventFlags.length
  return groups.sort((a, b) => size(b) - size(a) || a.label.localeCompare(b.label))
}

/** Plain message for a failed read/write (never the raw database text). */
export function flagsErrorMessage(err: { code?: string; message?: string } | null): string {
  if (err?.code === '42501') return 'Only admins can see or change flags.'
  if (err?.code === '42P01' || err?.code === 'PGRST202' || err?.code === 'PGRST205')
    return 'Flags are not set up in the database yet.'
  return 'Something went wrong. Try again in a moment.'
}

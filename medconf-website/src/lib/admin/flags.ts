// src/lib/admin/flags.ts
// Admin event flags (2026-12-15): the owner flags an event whose stored details look wrong, ticks what is wrong
// and adds a note. Flags are reviewed per source and the source's scraping is fixed. Table `event_flags` and the
// read function `admin_event_flags(p_status)` (migration 20261215000000_event_flags.sql) are admin-only.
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

export interface EventFlag {
  id: number
  conferenceId: number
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

/** The row to insert: fields in canonical order, deduplicated; blank note -> null. */
export function flagInsertRow(conferenceId: number, d: FlagDraft) {
  const set = new Set(d.fields)
  return {
    conference_id: conferenceId,
    fields: FLAG_FIELDS.filter((f) => set.has(f)),
    note: d.note.trim() || null,
  }
}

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
    if (id === null || conferenceId === null || !isStatus(o.status)) continue
    out.push({
      id,
      conferenceId,
      fields: Array.isArray(o.fields) ? o.fields.filter(isField) : [],
      note: str(o.note),
      status: o.status,
      resolutionNote: str(o.resolution_note),
      createdAt: str(o.created_at) ?? '',
      resolvedAt: str(o.resolved_at),
      conferenceName: str(o.conference_name) ?? `Event ${conferenceId}`,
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
  sourceId: number | null
  sourceName: string
  flags: EventFlag[]
  /** field -> number of flags in this group that name it */
  fieldCounts: Partial<Record<FlagField, number>>
}

/** Flags grouped by source: most flags first, then source name; flags inside a group newest first. */
export function groupFlagsBySource(flags: EventFlag[]): FlagGroup[] {
  const byKey = new Map<string, FlagGroup>()
  for (const f of flags) {
    const key = f.sourceId === null ? 'none' : String(f.sourceId)
    let g = byKey.get(key)
    if (!g) {
      g = { sourceId: f.sourceId, sourceName: f.sourceName ?? 'Unknown source', flags: [], fieldCounts: {} }
      byKey.set(key, g)
    }
    g.flags.push(f)
    for (const field of f.fields) g.fieldCounts[field] = (g.fieldCounts[field] ?? 0) + 1
  }
  const groups = [...byKey.values()]
  for (const g of groups) g.flags.sort((a, b) => b.createdAt.localeCompare(a.createdAt))
  return groups.sort((a, b) => b.flags.length - a.flags.length || a.sourceName.localeCompare(b.sourceName))
}

/** Plain message for a failed read/write (never the raw database text). */
export function flagsErrorMessage(err: { code?: string; message?: string } | null): string {
  if (err?.code === '42501') return 'Only admins can see or change flags.'
  if (err?.code === '42P01' || err?.code === 'PGRST202' || err?.code === 'PGRST205')
    return 'Flags are not set up in the database yet.'
  return 'Something went wrong. Try again in a moment.'
}

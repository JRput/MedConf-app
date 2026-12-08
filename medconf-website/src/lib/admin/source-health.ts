// src/lib/admin/source-health.ts
// Brief F §F9: view-model for /admin/sources. The data comes from the admin-only SECURITY DEFINER
// function `admin_source_health()` (no service key in the website). Rows are
//   (source_id, source_name, society, is_active, run_date, rag, payload jsonb)
// where payload carries last_run_status, live_events, sessions, freshness_median_days, freshness_max_days,
// oldest_unchecked_id, accuracy_pct_7d, field_accuracy, open_contradictions, coverage, last_structural_alarm,
// desc_good_pct, ai_due, ai_done, ai_deferred. Every key may be missing or the wrong type; nothing here
// throws on a malformed row.

export type Rag = 'red' | 'amber' | 'green' | 'grey'
export const RAG_ORDER: Record<Rag, number> = { red: 0, amber: 1, green: 2, grey: 3 }
export const RAG_LABEL: Record<Rag, string> = { red: 'Red', amber: 'Amber', green: 'Green', grey: 'No data' }

export interface SourceHealthRow {
  sourceId: number
  name: string
  society: string | null
  isActive: boolean
  runDate: string | null
  rag: Rag
  lastRunStatus: string | null
  liveEvents: number | null
  sessions: number | null
  freshnessMedianDays: number | null
  freshnessMaxDays: number | null
  oldestUncheckedId: number | null
  accuracyPct7d: number | null
  /** field name -> accuracy % (0-100) */
  fieldAccuracy: Record<string, number>
  openContradictions: number | null
  /** A single coverage % when the payload carries a number, else per-field percentages. */
  coveragePct: number | null
  coverage: Record<string, number>
  lastStructuralAlarm: string | null
  descGoodPct: number | null
  aiDue: number | null
  aiDone: number | null
  aiDeferred: number | null
}

function num(v: unknown): number | null {
  if (typeof v === 'number') return Number.isFinite(v) ? v : null
  if (typeof v === 'string' && v.trim() !== '') {
    const n = Number(v)
    return Number.isFinite(n) ? n : null
  }
  return null
}

function str(v: unknown): string | null {
  if (typeof v === 'string') return v.trim() === '' ? null : v
  if (typeof v === 'number' || typeof v === 'boolean') return String(v)
  if (v && typeof v === 'object') {
    // e.g. { at: '2026-12-06', text: '...' }
    const o = v as Record<string, unknown>
    const at = typeof o.at === 'string' ? o.at : typeof o.date === 'string' ? o.date : null
    const text = typeof o.text === 'string' ? o.text : typeof o.message === 'string' ? o.message : null
    const joined = [at, text].filter(Boolean).join(' · ')
    return joined || null
  }
  return null
}

function numMap(v: unknown): Record<string, number> {
  const out: Record<string, number> = {}
  if (v && typeof v === 'object' && !Array.isArray(v)) {
    for (const [k, raw] of Object.entries(v as Record<string, unknown>)) {
      const n = num(raw)
      if (n !== null) out[k] = n
    }
  }
  return out
}

export function normaliseRag(v: unknown): Rag {
  const s = typeof v === 'string' ? v.trim().toLowerCase() : ''
  if (s === 'red' || s === 'amber' || s === 'green') return s
  if (s === 'yellow' || s === 'orange') return 'amber'
  return 'grey'
}

/** One raw RPC row -> view-model; null when it has no usable source id. */
export function parseSourceRow(raw: unknown): SourceHealthRow | null {
  if (!raw || typeof raw !== 'object') return null
  const r = raw as Record<string, unknown>
  const id = num(r.source_id)
  if (id === null) return null
  const p = r.payload && typeof r.payload === 'object' && !Array.isArray(r.payload) ? (r.payload as Record<string, unknown>) : {}
  const coverageNumber = num(p.coverage)
  return {
    sourceId: id,
    name: typeof r.source_name === 'string' && r.source_name ? r.source_name : `Source ${id}`,
    society: typeof r.society === 'string' && r.society ? r.society : null,
    isActive: r.is_active !== false,
    runDate: typeof r.run_date === 'string' && r.run_date ? r.run_date : null,
    rag: normaliseRag(r.rag),
    lastRunStatus: str(p.last_run_status),
    liveEvents: num(p.live_events),
    sessions: num(p.sessions),
    freshnessMedianDays: num(p.freshness_median_days),
    freshnessMaxDays: num(p.freshness_max_days),
    oldestUncheckedId: num(p.oldest_unchecked_id),
    accuracyPct7d: num(p.accuracy_pct_7d),
    fieldAccuracy: numMap(p.field_accuracy),
    openContradictions: num(p.open_contradictions),
    coveragePct: coverageNumber,
    coverage: coverageNumber === null ? numMap(p.coverage) : {},
    lastStructuralAlarm: str(p.last_structural_alarm),
    descGoodPct: num(p.desc_good_pct),
    aiDue: num(p.ai_due),
    aiDone: num(p.ai_done),
    aiDeferred: num(p.ai_deferred),
  }
}

/** Parse the whole RPC result; when a source appears on several run dates only its latest row is kept. */
export function parseSourceHealth(data: unknown): SourceHealthRow[] {
  if (!Array.isArray(data)) return []
  const latest = new Map<number, SourceHealthRow>()
  for (const raw of data) {
    const row = parseSourceRow(raw)
    if (!row) continue
    const prev = latest.get(row.sourceId)
    if (!prev || (row.runDate ?? '') >= (prev.runDate ?? '')) latest.set(row.sourceId, row)
  }
  return [...latest.values()]
}

export type SortKey =
  | 'rag' | 'name' | 'live' | 'freshness' | 'accuracy' | 'contradictions' | 'descriptions' | 'ai'
export type SortDir = 'asc' | 'desc'

export const SORT_LABEL: Record<SortKey, string> = {
  rag: 'Health',
  name: 'Source',
  live: 'Live events',
  freshness: 'Oldest read (days)',
  accuracy: 'Accuracy, 7 nights',
  contradictions: 'Open contradictions',
  descriptions: 'Good descriptions',
  ai: 'AI descriptions due',
}

/** The natural first direction when a column is chosen: worst first. */
export const DEFAULT_DIR: Record<SortKey, SortDir> = {
  rag: 'asc', // red first
  name: 'asc',
  live: 'desc',
  freshness: 'desc', // stalest first
  accuracy: 'asc', // lowest first
  contradictions: 'desc',
  descriptions: 'asc', // lowest first
  ai: 'desc',
}

function sortValue(r: SourceHealthRow, key: SortKey): number | string | null {
  switch (key) {
    case 'rag': return RAG_ORDER[r.rag]
    case 'name': return r.name.toLowerCase()
    case 'live': return r.liveEvents
    case 'freshness': return r.freshnessMaxDays
    case 'accuracy': return r.accuracyPct7d
    case 'contradictions': return r.openContradictions
    case 'descriptions': return r.descGoodPct
    case 'ai': return r.aiDue
  }
}

/** Stable sort; rows with no value for the column always go last, whichever way it is sorted. Ties: worst health, then name. */
export function sortSources(rows: readonly SourceHealthRow[], key: SortKey, dir: SortDir): SourceHealthRow[] {
  const sign = dir === 'asc' ? 1 : -1
  return [...rows].sort((a, b) => {
    const va = sortValue(a, key)
    const vb = sortValue(b, key)
    if (va === null && vb !== null) return 1
    if (vb === null && va !== null) return -1
    if (va !== null && vb !== null && va !== vb) {
      return (typeof va === 'string' ? va.localeCompare(vb as string) : (va as number) - (vb as number)) * sign
    }
    return RAG_ORDER[a.rag] - RAG_ORDER[b.rag] || a.name.localeCompare(b.name)
  })
}

export function ragCounts(rows: readonly SourceHealthRow[]): Record<Rag, number> {
  const c: Record<Rag, number> = { red: 0, amber: 0, green: 0, grey: 0 }
  for (const r of rows) c[r.rag]++
  return c
}

/** The directory filtered to this source's society (existing ?society= param); null when it has none. */
export function sourceEventsHref(r: Pick<SourceHealthRow, 'society'>): string | null {
  return r.society ? `/conferences?society=${encodeURIComponent(r.society)}` : null
}

export function pct(n: number | null): string {
  if (n === null) return '—'
  const rounded = Math.round(n * 10) / 10
  return `${Number.isInteger(rounded) ? rounded : rounded.toFixed(1)}%`
}

export function days(n: number | null): string {
  return n === null ? '—' : `${Math.round(n)} d`
}

export function count(n: number | null): string {
  return n === null ? '—' : n.toLocaleString('en-GB')
}

/** A friendly message for a failed RPC; the raw text is never shown. */
export function sourceHealthErrorMessage(error: { code?: string; message?: string } | null | undefined): string {
  const text = `${error?.code ?? ''} ${error?.message ?? ''}`
  if (/PGRST202|42883|could not find the function|does not exist/i.test(text)) {
    return 'The source health report is not available yet: its database function has not been applied.'
  }
  if (/42501|permission denied|not authori[sz]ed|forbidden|insufficient/i.test(text)) {
    return 'Your account is not allowed to read the source health report.'
  }
  return 'The source health report could not be loaded. Try again in a moment.'
}

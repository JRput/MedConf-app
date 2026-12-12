// Brief D — totals for one period. Pure.
import type { CpdEntry } from './types'

export interface CpdBreakdownRow {
  key: string
  label: string
  events: number
  points: number
}

export interface CpdTotals {
  /** Confirmed points only (event-sourced or entered by the user). */
  points: number
  events: number
  /** Entries still waiting for the user to enter points. */
  needingPoints: number
  bySpecialty: CpdBreakdownRow[]
  byType: CpdBreakdownRow[]
}

export const EVENT_TYPE_LABELS: Record<string, string> = {
  conference: 'Conference',
  course: 'Course',
  workshop: 'Workshop',
  webinar: 'Webinar',
  other: 'Other',
}

/** Points are stored to one decimal; sum in tenths to avoid 0.1 + 0.2 drift. */
const tenths = (n: number) => Math.round(n * 10)

/** An entry's points count only when confirmed and a number is present; needs_input never adds points. */
export function countedTenths(e: Pick<CpdEntry, 'cpd_points' | 'points_status'>): number {
  return e.points_status === 'confirmed' && e.cpd_points != null ? tenths(Number(e.cpd_points)) : 0
}

function breakdown(entries: CpdEntry[], keyOf: (e: CpdEntry) => string, labelOf: (k: string) => string): CpdBreakdownRow[] {
  const map = new Map<string, { events: number; tenths: number }>()
  for (const e of entries) {
    const k = keyOf(e)
    const row = map.get(k) ?? { events: 0, tenths: 0 }
    row.events += 1
    row.tenths += countedTenths(e)
    map.set(k, row)
  }
  return [...map.entries()]
    .map(([key, r]) => ({ key, label: labelOf(key), events: r.events, points: r.tenths / 10 }))
    .sort((a, b) => {
      if (a.key === 'Other') return 1
      if (b.key === 'Other') return -1
      return b.points - a.points || b.events - a.events || a.label.localeCompare(b.label)
    })
}

export function computeTotals(entries: CpdEntry[]): CpdTotals {
  return {
    points: entries.reduce((s, e) => s + countedTenths(e), 0) / 10,
    events: entries.length,
    needingPoints: entries.filter(e => e.points_status === 'needs_input').length,
    bySpecialty: breakdown(entries, e => e.specialty?.trim() || 'Other', k => k),
    byType: breakdown(entries, e => e.event_type ?? 'other', k => EVENT_TYPE_LABELS[k] ?? 'Other'),
  }
}

export function formatPoints(n: number): string {
  return Number.isInteger(n) ? String(n) : n.toFixed(1)
}

// src/lib/checked-on.ts
// Brief F §F3 "Checked on" line. Shows when the scraper last read the event's own page, and (where
// stored) when a single field was last seen there. Shows NOTHING rather than an old date presented as
// fresh: no read date, or a last read that failed, hides every date. Columns come from the Brief F
// migration; a missing column simply reads as null.

import type { Conference, PricingTier } from './types'

/** Outcomes of the last detail read that mean the stored values were NOT re-confirmed. */
export const READ_FAILED_OUTCOMES: ReadonlySet<string> = new Set(['failed', 'blocked', 'error_page'])

const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "7 Dec 2026" from an ISO date or timestamp (UTC calendar day); null when absent or unparseable. */
export function formatCheckedDate(iso: string | null | undefined): string | null {
  if (!iso) return null
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return null
  return `${d.getUTCDate()} ${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}`
}

type CheckedFields = Pick<Conference, 'last_detail_at' | 'last_detail_outcome'>

/** True when the last read of the organiser's page failed (so no "checked" date may be shown). */
export function lastReadFailed(c: Pick<Conference, 'last_detail_outcome'>): boolean {
  return !!c.last_detail_outcome && READ_FAILED_OUTCOMES.has(c.last_detail_outcome)
}

/** The date for "Checked against the organiser's site on {date}", or null to hide the line. */
export function checkedOnDate(c: CheckedFields): string | null {
  if (!c.last_detail_at || lastReadFailed(c)) return null
  return formatCheckedDate(c.last_detail_at)
}

/** When the displayed fees were last written from the organiser's page (latest tier `written_at`). */
export function feesCheckedDate(c: CheckedFields, tiers: readonly Pick<PricingTier, 'written_at'>[]): string | null {
  if (lastReadFailed(c)) return null
  let best: number | null = null
  for (const t of tiers) {
    if (!t.written_at) continue
    const ms = new Date(t.written_at).getTime()
    if (!Number.isNaN(ms) && (best === null || ms > best)) best = ms
  }
  return best === null ? null : formatCheckedDate(new Date(best).toISOString())
}

/** When the abstract deadline (or, without one, the opening date) was last seen on the organiser's page. */
export function abstractCheckedDate(c: CheckedFields & Pick<Conference, 'field_evidence'>): string | null {
  if (lastReadFailed(c)) return null
  return formatCheckedDate(c.field_evidence?.abstract_deadline?.at ?? c.field_evidence?.abstract_opens?.at)
}

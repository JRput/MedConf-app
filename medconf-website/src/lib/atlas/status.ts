// Pin colour = abstract status, read through the site's ONE abstract rule (src/lib/event/abstract-status.ts), so a pin,
// a card and the event page can never disagree.
//
// Mapping (recorded in the ATLAS-B1 report):
//   open-dated, deadline 0–14 days away  -> 'closing'  (the same 14 days at which the helper's pill reads
//                                                        "Abstracts close in N days" / today / tomorrow)
//   open-dated (15+ days) / open-undated -> 'open'
//   closed (past deadline or "… — closed" note) -> 'closed'
//   none / call-listed / dated-unconfirmed -> 'none'   (no confirmed open call: "No abstract information")
// Priority when several events share a pin: closing > open > none > closed.

import { abstractStatus, type AbstractStatus } from '@/lib/event/abstract-status'

export type PinStatus = 'closing' | 'open' | 'none' | 'closed'

/** Highest priority first. */
export const STATUS_PRIORITY: readonly PinStatus[] = ['closing', 'open', 'none', 'closed']

/** Days before the deadline at which an open call counts as closing soon (the helper's warning window). */
export const CLOSING_SOON_DAYS = 14

export const STATUS_WORDS: Record<PinStatus, string> = {
  closing: 'Abstracts closing soon',
  open: 'Abstracts open',
  none: 'No abstract information',
  closed: 'Abstracts closed',
}

export function pinStatusOf(s: AbstractStatus): PinStatus {
  switch (s.kind) {
    case 'open-dated':
      return s.days !== null && s.days <= CLOSING_SOON_DAYS ? 'closing' : 'open'
    case 'open-undated':
      return 'open'
    case 'closed':
      return 'closed'
    default:
      return 'none'
  }
}

export interface AbstractFacts {
  open: boolean
  deadline: string | null | undefined
  note: string | null | undefined
}

export function pinStatus(facts: AbstractFacts, today?: string): PinStatus {
  return pinStatusOf(abstractStatus({ open: facts.open, deadline: facts.deadline, note: facts.note }, today))
}

/**
 * Codes for the date-independent part of the rule (no deadline): the server reads the stored note, the browser
 * never needs it. A dated call is re-read in the browser from (open, deadline) with the visitor's own "today".
 */
export const UNDATED_CODES: readonly PinStatus[] = ['none', 'open', 'closed']

export function undatedCode(open: boolean, note: string | null): number {
  const s = pinStatus({ open, deadline: null, note })
  const i = UNDATED_CODES.indexOf(s)
  return i < 0 ? 0 : i
}

export function statusFromCompact(open: boolean, deadline: string | null, undated: number, today?: string): PinStatus {
  if (deadline) {
    const s = abstractStatus({ open, deadline, note: null }, today)
    // An unreadable date falls back to the undated reading, exactly as the helper does with the real note.
    if (s.days !== null) return pinStatusOf(s)
  }
  return UNDATED_CODES[undated] ?? 'none'
}

export interface StatusCounts {
  closing: number
  open: number
  none: number
  closed: number
}

export function emptyCounts(): StatusCounts {
  return { closing: 0, open: 0, none: 0, closed: 0 }
}

/** The colour a pin takes: the highest-priority status present among its events. */
export function bestStatus(c: StatusCounts): PinStatus {
  for (const s of STATUS_PRIORITY) if (c[s] > 0) return s
  return 'closed'
}

/** The status line in words for a tooltip ("Abstracts: 2 closing soon · 50 open"). Never colour alone. */
export function statusSummary(c: StatusCounts): string {
  const fmt = (n: number) => n.toLocaleString('en-GB')
  const parts: string[] = []
  if (c.closing) parts.push(`${fmt(c.closing)} closing soon`)
  if (c.open) parts.push(`${fmt(c.open)} open`)
  if (parts.length) return `Abstracts: ${parts.join(' · ')}`
  return c.none ? 'No open calls for abstracts' : 'Abstract calls closed'
}

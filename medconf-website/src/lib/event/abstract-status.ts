// One reading of an event's abstract-submission state, shared by the event page, the calendar panel and the
// directory summary card, so the status word, the deadline line and the pill can never disagree.
//
// Inputs are the three stored facts: the open flag, the deadline date and the free-text note. A real date beats
// the flag in one direction only: a deadline in the past is always "Closed", whatever the flag says. A flag that is
// false never produces an "open" pill, even when a future date is stored (that is a call whose opening is not
// confirmed, e.g. "Submission opens 1 January 2027").

import { formatDateRange, parseIsoDate } from '@/lib/format'

export type AbstractKind =
  | 'open-dated'
  | 'open-undated'
  | 'closed'
  | 'dated-unconfirmed'
  | 'call-listed'
  | 'none'

export type PillVariant = 'danger' | 'warning' | 'info' | 'neutral'

export interface AbstractPill {
  text: string
  variant: PillVariant
  /** Closed pills are struck through. */
  struck: boolean
}

export interface AbstractStatus {
  kind: AbstractKind
  /** "Open", "Closed", "Call for abstracts", or null when the state makes no claim. */
  word: string | null
  /** ISO date or null. */
  deadline: string | null
  /** Formatted deadline ("27 Jan 2027") or null. */
  dateText: string | null
  /** "Deadline 27 Jan 2027", "Deadline was 27 Jan 2027", "Deadline not published yet", or null (none). */
  deadlineLine: string | null
  /** Whole days from today to the deadline; null without a deadline. */
  days: number | null
  /** Urgency or closed pill; null when the state must not show one. */
  pill: AbstractPill | null
  /** Trimmed stored note, or null. */
  note: string | null
  /** True when the note says nothing beyond what the state already shows. */
  noteIsGeneric: boolean
  /** Small muted line for a dated call whose opening is not confirmed. */
  hint: string | null
}

export interface AbstractInput {
  open: boolean
  deadline: string | null | undefined
  note: string | null | undefined
}

/**
 * Notes that only point at the page ("see page for submission date"). Exact match after trim, lower-case,
 * whitespace collapse and trailing-full-stop removal; nothing is matched by keyword.
 */
export const GENERIC_ABSTRACT_NOTES: readonly string[] = [
  'call for papers \u2014 see page for submission date',
  'call for papers - see page for submission date',
  'call for papers: see page for submission date',
  'call for abstracts \u2014 see page for submission date',
  'call for abstracts - see page for submission date',
  'see page for submission date',
  'see event page for details',
  'see event page',
  'see page for details',
  'see website for details',
]

function normaliseNote(note: string): string {
  return note.trim().toLowerCase().replace(/\s+/g, ' ').replace(/\.$/, '')
}

/**
 * Scraper boilerplate shapes seen in live data (21 Dec 2026 count): "<kind> — see page for submission date"
 * (Abstract submission 44, Call for papers 28, Poster submissions 12, Poster competition, Presentation proposals,
 * Call for posters) and the provenance line "Deadline from call for papers (<site>)". They add nothing next to a
 * dated line, so they are treated as generic too.
 */
const GENERIC_NOTE_SHAPES: readonly RegExp[] = [
  /^[a-z' ]{3,40}\s*[\u2014\u2013:-]\s*see (the )?(event )?page for (the )?submission date$/,
  /^deadline from call for papers \([^)]{1,120}\)$/,
]

export function isGenericAbstractNote(note: string | null | undefined): boolean {
  if (!note || !note.trim()) return false
  const n = normaliseNote(note)
  return GENERIC_ABSTRACT_NOTES.includes(n) || GENERIC_NOTE_SHAPES.some((re) => re.test(n))
}

/** The scraper's own "<kind> \u2014 closed" note ("Abstract submission \u2014 closed"): the page says the call is over, without a date. */
export function isClosedAbstractNote(note: string | null | undefined): boolean {
  return !!note && /^[a-z' ]{3,40}\s*[\u2014\u2013:-]\s*closed$/.test(normaliseNote(note))
}

/** Local calendar date as YYYY-MM-DD. */
export function localTodayIso(now: Date = new Date()): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}`
}

function daysBetween(todayIso: string, iso: string): number | null {
  const a = parseIsoDate(todayIso)
  const b = parseIsoDate(iso)
  if (!a || !b) return null
  return Math.round((b.getTime() - a.getTime()) / 86_400_000)
}

/**
 * Urgency pill for a deadline `days` away (>= 0).
 *   0-3 danger, 4-14 warning ("Abstracts close in N days"), 15+ neutral-info "Abstracts open".
 */
export function deadlinePill(days: number, label = 'Abstracts'): AbstractPill {
  const variant: PillVariant = days <= 3 ? 'danger' : days <= 14 ? 'warning' : 'info'
  const text =
    days === 0
      ? `${label} close today`
      : days === 1
        ? `${label} close tomorrow`
        : days <= 14
          ? `${label} close in ${days} days`
          : `${label} open`
  return { text, variant, struck: false }
}

export function closedPill(label = 'Abstracts'): AbstractPill {
  return { text: `${label} closed`, variant: 'neutral', struck: true }
}

export function abstractStatus(input: AbstractInput, today: string = localTodayIso()): AbstractStatus {
  const note = input.note?.trim() ? input.note.trim() : null
  const days = input.deadline ? daysBetween(today, input.deadline) : null
  const deadline = days === null ? null : (input.deadline as string)
  const dateText = deadline ? formatDateRange(deadline, null) : null
  const base = { deadline, dateText, days, note, noteIsGeneric: isGenericAbstractNote(note) }

  if (days === null) {
    if (!note) {
      return { ...base, kind: 'none', word: null, deadlineLine: null, pill: null, hint: null, noteIsGeneric: false }
    }
    if (input.open) {
      return {
        ...base,
        kind: 'open-undated',
        word: 'Open',
        deadlineLine: 'Deadline not published yet',
        pill: { text: 'Abstracts open', variant: 'info', struck: false },
        hint: null,
      }
    }
    if (isClosedAbstractNote(note)) {
      return {
        ...base,
        kind: 'closed',
        word: 'Closed',
        deadlineLine: null,
        pill: closedPill(),
        hint: null,
        // "Poster submissions — closed" still says which call; "Abstract submission — closed" only repeats the state
        noteIsGeneric: /^abstract submissions?\b/.test(normaliseNote(note)),
      }
    }
    return {
      ...base,
      kind: 'call-listed',
      word: 'Call for abstracts',
      deadlineLine: 'Deadline not published yet',
      pill: null,
      hint: null,
    }
  }

  if (days < 0) {
    return {
      ...base,
      kind: 'closed',
      word: 'Closed',
      deadlineLine: `Deadline was ${dateText}`,
      pill: closedPill(),
      hint: null,
    }
  }

  if (input.open) {
    return {
      ...base,
      kind: 'open-dated',
      word: 'Open',
      deadlineLine: `Deadline ${dateText}`,
      pill: deadlinePill(days),
      hint: null,
    }
  }

  return {
    ...base,
    kind: 'dated-unconfirmed',
    word: null,
    deadlineLine: `Deadline ${dateText}`,
    pill: null,
    hint: "Check the organiser's site for when submissions open.",
  }
}

/** The note, unless it adds nothing next to a state that already shows a dated line or says "Closed". */
export function informativeNote(s: AbstractStatus): string | null {
  if (!s.note) return null
  const dated = s.kind === 'open-dated' || s.kind === 'closed' || s.kind === 'dated-unconfirmed'
  if (dated && s.noteIsGeneric) return null
  return s.note
}

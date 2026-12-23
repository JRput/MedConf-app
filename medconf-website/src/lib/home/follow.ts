// src/lib/home/follow.ts
//
// Illustration data for the "Follow societies, choose specialties" tile. It mirrors the real site: societies are
// followed with a Follow button, specialties are chosen in Settings, the directory's "For you" list shows both, and
// one daily bell alert says "N new events for you" with "From societies you follow (A, B): names" / "<Specialty>:
// names" lines (fire_specialty_alerts.py). The list rows are invented events (no fees, CPD or venues), come from
// SPECIALTY chips only and never carry a society code; the chip counts are live and come from the homepage's data.

export interface FollowChip {
  key: string
  /** Shown on the chip. */
  label: string
  kind: 'society' | 'specialty'
  /** Where the live count lives: the society code, or the specialty slug. */
  countKey: string
  on: boolean
}

export interface FeedRow {
  /** The specialty chip that brings this row in. Society chips never add rows. */
  key: string
  /** The specialty the invented event sits in (never a society code). */
  tag: string
  title: string
  /** An invented day and month, like the directory's date column. */
  date: string
}

export const FOLLOW_CHIPS: readonly FollowChip[] = [
  { key: 'RCGP', label: 'RCGP', kind: 'society', countKey: 'RCGP', on: true },
  { key: 'Oncology', label: 'Oncology', kind: 'specialty', countKey: 'oncology', on: true },
  { key: 'ESMO', label: 'ESMO', kind: 'society', countKey: 'ESMO', on: true },
  { key: 'BTS', label: 'BTS', kind: 'society', countKey: 'BTS', on: false },
  { key: 'Paediatrics', label: 'Paediatrics', kind: 'specialty', countKey: 'paediatrics', on: false },
  { key: 'Radiology', label: 'Radiology & Imaging', kind: 'specialty', countKey: 'radiology-imaging', on: false },
]

/** Invented events, each triggered by a SPECIALTY chip only: never paired with a society, never "because" of one. */
export const FEED_ROWS: readonly FeedRow[] = [
  { key: 'Oncology', tag: 'Oncology', title: 'Breast cancer update day', date: '03 Feb' },
  { key: 'Paediatrics', tag: 'Paediatrics', title: 'Acute paediatrics update day', date: '11 Feb' },
  { key: 'Radiology', tag: 'Radiology & Imaging', title: 'CT chest reporting course', date: '22 Apr' },
  { key: 'Oncology', tag: 'Oncology', title: 'Radiotherapy masterclass', date: '14 May' },
]

export const FEED_MAX = 3

/** The rows for what is followed, in list order, at most `max`. */
export function feedFor(following: ReadonlySet<string>, max = FEED_MAX): FeedRow[] {
  return FEED_ROWS.filter((r) => following.has(r.key)).slice(0, max)
}

export function initialFollowing(): Set<string> {
  return new Set(FOLLOW_CHIPS.filter((c) => c.on).map((c) => c.key))
}

/** The live count for a chip, or null when the page has none for it (the chip then shows no number). */
export function chipCount(chip: FollowChip, counts: { societies: Record<string, number>; specialties: Record<string, number> }): number | null {
  const n = (chip.kind === 'society' ? counts.societies : counts.specialties)[chip.countKey]
  return typeof n === 'number' && Number.isFinite(n) && n > 0 ? n : null
}

export interface FollowAlert {
  title: string
  /** "From societies you follow (RCGP, ESMO): ..." / "<Specialty>: ..." (the real bell row wording). */
  lines: string[]
}

/**
 * The bell notification, worded like the real daily alert (fire_specialty_alerts.py): title "N new events for you",
 * or "N new {Specialty} events" for one specialty and no society; one line "From societies you follow (A, B): names"
 * and one "<Specialty>: names" per specialty. The rows are the specialty rows only. A society chip changes ONLY the
 * society part of the alert: it takes the first row's invented name (so the line reads like the real one) and never
 * adds an event. With societies followed and no specialty row, the society line says nothing has arrived yet.
 */
export function alertFor(following: ReadonlySet<string>): FollowAlert | null {
  const chips = FOLLOW_CHIPS.filter((c) => following.has(c.key))
  if (chips.length === 0) return null
  const societies = chips.filter((c) => c.kind === 'society')
  const specialties = chips.filter((c) => c.kind === 'specialty')
  const rows = feedFor(following, Infinity)
  const n = rows.length
  const noun = n === 1 ? 'event' : 'events'
  const title =
    n === 0 ? 'New events for you' : societies.length === 0 && specialties.length === 1 ? `${n} new ${specialties[0].label} ${noun}` : `${n} new ${noun} for you`
  const lines: string[] = []
  let rest = rows
  if (societies.length) {
    const head = `From societies you follow (${societies.map((c) => c.label).join(', ')})`
    if (rows.length) {
      lines.push(`${head}: ${rows[0].title}`)
      rest = rows.slice(1)
    } else {
      lines.push(`${head}: none yet`)
    }
  }
  for (const sp of specialties) {
    const names = rest.filter((r) => r.key === sp.key).map((r) => r.title)
    if (names.length) lines.push(`${sp.label}: ${names.join(', ')}`)
  }
  return { title, lines }
}

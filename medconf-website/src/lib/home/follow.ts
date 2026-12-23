// src/lib/home/follow.ts
//
// Illustration data for the "Follow societies, choose specialties" tile. It mirrors the real site: societies are
// followed with a Follow button, specialties are chosen in Settings, the directory's "For you" list shows both, and
// one daily bell alert says "N new events for you" with "From societies you follow: ..." / "In your specialty: ..."
// lines (lib/notifications.ts, fire_specialty_alerts.py). The list rows are invented events (no fees, CPD or
// venues) and never carry a society code; the chip counts are live and come from the homepage's own data.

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

export const FEED_ROWS: readonly FeedRow[] = [
  { key: 'ESMO', tag: 'Oncology', title: 'Breast cancer congress', date: '03 Feb' },
  { key: 'RCGP', tag: 'General practice', title: 'Minor surgery update course', date: '20 Jan' },
  { key: 'Oncology', tag: 'Oncology', title: 'Radiotherapy masterclass', date: '14 May' },
  { key: 'BTS', tag: 'Respiratory', title: 'Pleural disease masterclass', date: '09 Mar' },
  { key: 'Paediatrics', tag: 'Paediatrics', title: 'Acute paediatrics update day', date: '11 Feb' },
  { key: 'Radiology', tag: 'Radiology & Imaging', title: 'CT chest reporting course', date: '22 Apr' },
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
  /** "From societies you follow: ..." / "In your specialty: ..." */
  lines: string[]
}

/**
 * The bell notification for what is followed, worded like the real daily alert: one specialty and no society
 * reads "N new {Specialty} events", anything else "N new events for you". The count is the illustration's own.
 */
export function alertFor(following: ReadonlySet<string>): FollowAlert | null {
  const chips = FOLLOW_CHIPS.filter((c) => following.has(c.key))
  if (chips.length === 0) return null
  const societies = chips.filter((c) => c.kind === 'society')
  const specialties = chips.filter((c) => c.kind === 'specialty')
  const n = feedFor(following, Infinity).length
  const noun = n === 1 ? 'event' : 'events'
  const title = societies.length === 0 && specialties.length === 1 ? `${n} new ${specialties[0].label} ${noun}` : `${n} new ${noun} for you`
  const lines: string[] = []
  if (societies.length) lines.push(`From societies you follow: ${societies.map((c) => c.label).join(', ')}`)
  if (specialties.length) lines.push(`In your specialty: ${specialties.map((c) => c.label).join(', ')}`)
  return { title, lines }
}

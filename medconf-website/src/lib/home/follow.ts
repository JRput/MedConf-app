// src/lib/home/follow.ts
//
// Example data for the "Follow societies and specialties" tile (all labelled Example on the page): what the
// visitor follows decides which example rows show in "Your feed". No fees, CPD or venues; nothing real.

export interface FollowChip {
  key: string
  label: string
  /** Example event count shown in the chip. */
  count: number
  on: boolean
}

export interface FeedRow {
  key: string
  code: string
  title: string
  when: string
}

export const FOLLOW_CHIPS: readonly FollowChip[] = [
  { key: 'RCGP', label: 'RCGP', count: 145, on: true },
  { key: 'Oncology', label: 'Oncology', count: 127, on: true },
  { key: 'ESMO', label: 'ESMO', count: 67, on: true },
  { key: 'BTS', label: 'BTS', count: 34, on: false },
  { key: 'Paediatrics', label: 'Paediatrics', count: 67, on: false },
  { key: 'Radiology', label: 'Radiology & Imaging', count: 83, on: false },
]

export const FEED_ROWS: readonly FeedRow[] = [
  { key: 'ESMO', code: 'ESMO', title: 'Breast Cancer Congress', when: 'added today' },
  { key: 'RCGP', code: 'RCGP', title: 'Minor surgery update course', when: 'added 2 days ago' },
  { key: 'Oncology', code: 'Oncology', title: 'Radiotherapy masterclass', when: 'added this week' },
  { key: 'BTS', code: 'BTS', title: 'Pleural disease masterclass', when: 'added yesterday' },
  { key: 'Paediatrics', code: 'Paediatrics', title: 'Acute paediatrics update day', when: 'added 3 days ago' },
  { key: 'Radiology', code: 'Radiology', title: 'CT chest reporting course', when: 'added this week' },
]

export const FEED_MAX = 3

/** The newest rows for what is followed, in feed order, at most `max`. */
export function feedFor(following: ReadonlySet<string>, max = FEED_MAX): FeedRow[] {
  return FEED_ROWS.filter((r) => following.has(r.key)).slice(0, max)
}

export function initialFollowing(): Set<string> {
  return new Set(FOLLOW_CHIPS.filter((c) => c.on).map((c) => c.key))
}

/** The alert bar under the feed. */
export function alertLine(following: ReadonlySet<string>): string {
  return following.has('Oncology') ? '5 new Oncology events this week' : 'Alerts appear here for what you follow'
}

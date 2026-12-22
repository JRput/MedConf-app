// src/lib/home/hero.ts
//
// Pure copy helpers for the public homepage hero (mockup E, owner-approved 21 Dec 2026). No DOM, no network:
// the page passes in the counts it already loads (home_preview), so every number in the hero is real.

/** The headline in one place. Square brackets mark the accent phrase (owner: accent on "one click"). */
export const HOME_HEADLINE = 'Every medical conference, just [one click] away.'

export interface HeadlinePart {
  text: string
  accent: boolean
}

/** Split a headline into plain and accented runs. No brackets = one plain run. */
export function parseHeadline(source: string): HeadlinePart[] {
  const m = /^(.*?)\[(.+?)\](.*)$/.exec(source)
  if (!m) return [{ text: source, accent: false }]
  return [
    { text: m[1], accent: false },
    { text: m[2], accent: true },
    { text: m[3], accent: false },
  ].filter((p) => p.text.length > 0)
}

/** The headline as plain text (for metadata and tests). */
export function headlineText(source: string = HOME_HEADLINE): string {
  return parseHeadline(source)
    .map((p) => p.text)
    .join('')
}

export function wordCount(text: string): number {
  return text.trim().split(/\s+/).filter(Boolean).length
}

const n = (x: number) => x.toLocaleString('en-GB')

/** The hero subline (taste-skill: max 20 words), built from the page's real counts. */
export function heroSubline(events: number, societies: number): string {
  return `${n(events)} conferences, courses and CPD events from ${n(societies)} societies. Deadlines, reminders and your CPD log, in one place.`
}

/**
 * Freshness line for the status chips. The homepage does not load a "last updated" time (home_preview carries
 * none), so it states the schedule truthfully instead of a clock (Level-2 decision, K-HOME).
 */
export const HERO_FRESHNESS = 'Re-checked every morning'

/** The hero's corner status chips: live event count, freshness, society count. */
export function heroStatusChips(events: number, societies: number): { live: string; fresh: string; societies: string } {
  return {
    live: `Live · ${n(events)} events`,
    fresh: HERO_FRESHNESS,
    societies: `${n(societies)} societies`,
  }
}

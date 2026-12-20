// src/lib/event/your-grade.ts
// "Your price" for the event sidebar: the signed-in user's grade price under the site's price-for-grade rules
// (lib/grade-pricing.gradePriceFrom, the same function as the directory). Display only.

import { labelUntil } from '@/lib/headline-prices'
import { gradePriceFrom, matchEventTiers, toGrade, type GradePrice, type GradeTier } from '@/lib/grade-pricing'

export interface YourGradeTier extends GradeTier {
  fromCommunity?: boolean
}

/** Indices (into `tiers`) of the rows that match the grade. Community-reported tiers are never matched (as in the table). */
export function yourGradeIndices(grade: string | null | undefined, tiers: readonly YourGradeTier[]): number[] {
  const g = toGrade(grade)
  if (!g || g === 'Other') return []
  const scraped: number[] = []
  tiers.forEach((t, i) => {
    if (!t.fromCommunity) scraped.push(i)
  })
  const m = matchEventTiers(g, scraped.map((i) => tiers[i]))
  return [...m.keys()].sort((a, b) => a - b).map((k) => scraped[k])
}

/** A tier that reads as an early bird: the stored flag, or the label (same words headline-prices reads as the early phase). */
function readsAsEarlyBird(t: { tier_label: string | null; is_early_bird?: boolean | null }): boolean {
  return !!t.is_early_bird || /super[\s-]?early|early[\s-]?bird|\bearly\b|\badvance\b/i.test(t.tier_label ?? '')
}

/**
 * Can this tier be bought today? Owner data rule (CLAUDE.md §5b: correct beats complete): an early bird is offered
 * only while a KNOWN deadline has not passed. The deadline is `early_bird_deadline`, else the "until / by / before
 * <date>" written in its label; an early bird with no known deadline is left out (we cannot say it is still open).
 */
function isBuyableToday(t: { tier_label: string | null; is_early_bird?: boolean | null; early_bird_deadline?: string | null }, today: string): boolean {
  if (!readsAsEarlyBird(t)) return true
  const deadline = t.early_bird_deadline ? t.early_bird_deadline.slice(0, 10) : labelUntil(t.tier_label)
  return !!deadline && deadline >= today
}

/**
 * "Your price" for the event sidebar: the site's own price-for-grade rule (`gradePriceFrom`, the function behind the
 * directory's "from £X for <grade>") applied to the event's scraped tiers. So a member-only £0 rate is never "Free" on
 * its own, "on request" and other-population / conditional rates never count, and tiers in more than one currency give
 * nothing. Display-side exclusions on top: community-reported tiers (unconfirmed free text) and early-bird tiers that
 * are not provably still open (deadline before `today`, or no deadline known — see `isBuyableToday`). Matching runs on
 * ALL scraped tiers first (so the matcher sees the same labels as the directory), then matched tiers that cannot be
 * bought are dropped before `gradePriceFrom` prices what is left. Null = show no "Your price" line.
 */
export function yourGradePrice(
  grade: string | null | undefined,
  tiers: readonly (YourGradeTier & { is_early_bird?: boolean | null; early_bird_deadline?: string | null })[],
  today: string,
): GradePrice | null {
  const g = toGrade(grade)
  if (!g || g === 'Other') return null
  const scraped = tiers.filter((t) => !t.fromCommunity)
  const matched = matchEventTiers(g, scraped)
  const live = scraped.filter((t, i) => !matched.has(i) || isBuyableToday(t, today))
  return gradePriceFrom(g, live)
}

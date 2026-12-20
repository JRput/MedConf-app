// src/lib/event/your-grade.ts
// "Your price" for the event sidebar: the signed-in user's grade price under the site's price-for-grade rules
// (lib/grade-pricing.gradePriceFrom, the same function as the directory). Display only.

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

/**
 * "Your price" for the event sidebar: the site's own price-for-grade rule (`gradePriceFrom`, the function behind the
 * directory's "from £X for <grade>") applied to the event's scraped tiers. So a member-only £0 rate is never "Free" on
 * its own, "on request" and other-population / conditional rates never count, and tiers in more than one currency give
 * nothing. Two display-side exclusions on top: community-reported tiers (unconfirmed free text) and early-bird tiers
 * whose deadline is before `today` (a price that can no longer be bought). Null = show no "Your price" line.
 */
export function yourGradePrice(
  grade: string | null | undefined,
  tiers: readonly (YourGradeTier & { is_early_bird?: boolean | null; early_bird_deadline?: string | null })[],
  today: string,
): GradePrice | null {
  const g = toGrade(grade)
  if (!g || g === 'Other') return null
  const live = tiers.filter((t) => {
    if (t.fromCommunity) return false
    const deadline = t.early_bird_deadline ? t.early_bird_deadline.slice(0, 10) : null
    return !(t.is_early_bird && deadline && deadline < today)
  })
  return gradePriceFrom(g, live)
}

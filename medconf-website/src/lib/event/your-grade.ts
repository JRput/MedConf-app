// src/lib/event/your-grade.ts
// "Your price" for the event sidebar and the fee table summary: the ticket the signed-in user's grade matches,
// decided by the same matcher as the highlighted fee rows (lib/grade-pricing.matchEventTiers). Display only.

import { matchEventTiers, toGrade, type GradeTier } from '@/lib/grade-pricing'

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

/** The one matching ticket to quote: the cheapest in the first match's currency. Null when nothing matches. */
export function pickYourPrice<T extends YourGradeTier>(grade: string | null | undefined, tiers: readonly T[]): T | null {
  const idx = yourGradeIndices(grade, tiers)
  if (idx.length === 0) return null
  const first = tiers[idx[0]]
  let best = first
  for (const i of idx) {
    const t = tiers[i]
    if ((t.currency ?? null) === (first.currency ?? null) && Number(t.price_gbp) < Number(best.price_gbp)) best = t
  }
  return best
}

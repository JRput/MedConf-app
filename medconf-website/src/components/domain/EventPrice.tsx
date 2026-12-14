import type { DirectoryEvent } from '@/lib/directory'
import { gradeShortName } from '@/lib/grade-pricing'
import { PriceLabel, gradePriceCaption, gradePriceNote } from './PriceLabel'

/**
 * The price cell of a directory row / card. UX Brief E §2: when the event has a confident match for the signed-in
 * user's grade (`event.gradePrice`, lib/grade-pricing.ts) it shows "from £X for <grade>" instead of the overall
 * minimum (short grade name, member / non-member caption, "approx. £" for a non-GBP price); otherwise the overall
 * price exactly as before.
 */
export function EventPrice({ event, size, className }: { event: DirectoryEvent; size?: 'sm' | 'md'; className?: string }) {
  const gp = event.gradePrice
  if (gp) {
    return (
      <PriceLabel
        min={gp.min}
        max={gp.max}
        currency={gp.currency}
        forGrade={gradeShortName(gp.grade)}
        gradeNote={gradePriceNote(gp)}
        gradeCaption={gradePriceCaption(gp)}
        gradeMembersOnly={!!gp.membersOnly}
        approxGbp={gp.approxGbp}
        approxVisible
        size={size}
        className={className}
      />
    )
  }
  return (
    <PriceLabel
      min={event.priceMin}
      max={event.priceMax}
      currency={event.currency}
      href={event.organiserUrl}
      approxGbp={event.priceFromGbp}
      approxVisible
      size={size}
      className={className}
    />
  )
}

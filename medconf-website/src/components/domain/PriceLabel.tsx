import { ArrowUpRight } from 'lucide-react'
import { cn } from '@/lib/utils'
import { formatMoney } from '@/lib/format'
import type { GradePrice } from '@/lib/grade-pricing'

/** "Member from £150 · non-member from £250" when the grade's matches include both kinds (brief: show both). */
export function gradePriceNote(gp: Pick<GradePrice, 'memberMin' | 'nonMemberMin' | 'currency'>): string | null {
  if (gp.memberMin === null || gp.nonMemberMin === null) return null
  return `Member from ${formatMoney(gp.memberMin, gp.currency)} · non-member from ${formatMoney(gp.nonMemberMin, gp.currency)}`
}

/**
 * Price is one of the top three decision factors, so it gets the mono face and
 * tabular figures — a column of prices should scan vertically.
 *
 * Four states, all real in the data:
 *   free     min === 0 and no paid tier
 *   exact    one tier, or min === max
 *   from     several tiers → "from £185" (the cheapest is what a registrar cares
 *            about; the full band lives on the detail page)
 *   unknown  no pricing scraped yet → "See organiser site", never a blank cell.
 *   grade    (UX Brief E §2, `forGrade` set) the lowest price of the tickets matching the signed-in user's grade:
 *            "from £150" + "for Registrar" ("Free for Registrar" when every match is free).
 *            With `href` it is a small external link to the organiser (it stops
 *            click propagation and sits above a row's stretched link, so the
 *            row still opens the event when anything else is clicked).
 */
export function PriceLabel({
  min,
  max,
  currency,
  size = 'sm',
  href,
  approxGbp,
  approxVisible = false,
  forGrade,
  gradeNote,
  className,
}: {
  min: number | null | undefined
  max?: number | null
  currency?: string | null
  size?: 'sm' | 'md'
  /** Organiser URL; only used in the unknown state. */
  href?: string | null
  /**
   * Lowest fee converted to pounds. Shown as "approx. £X" (title always; printed under the price
   * when `approxVisible`) for a non-GBP price, because the directory's price bands use the pound value.
   */
  approxGbp?: number | null
  approxVisible?: boolean
  /** The user's grade when min/max are that grade's matching tickets (directory "from £X for <grade>"). */
  forGrade?: string | null
  /** Extra detail for the grade price (member / non-member), shown as the title and to screen readers. */
  gradeNote?: string | null
  className?: string
}) {
  const text = size === 'md' ? 'text-[0.9375rem]' : 'text-[0.8125rem]'

  if (min === null || min === undefined) {
    if (href) {
      return (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          onClick={(e) => e.stopPropagation()}
          className={cn(
            'relative z-10 inline-flex items-center gap-0.5 whitespace-nowrap text-fg-subtle hover:text-brand-text hover:underline',
            text,
            className
          )}
        >
          See organiser site
          <ArrowUpRight className="size-3 shrink-0" strokeWidth={1.75} aria-hidden />
        </a>
      )
    }
    return <span className={cn('text-fg-subtle', text, className)}>See organiser site</span>
  }

  if (forGrade) {
    const free = min === 0 && (max === 0 || max === null || max === undefined)
    const range = typeof max === 'number' && max > min
    return (
      <span
        className={cn('inline-flex flex-col items-end text-right', text, className)}
        title={gradeNote ?? undefined}
        data-grade-price="true"
      >
        <span className={cn('type-numeric font-medium', free ? 'text-ok-text' : 'text-fg')}>
          {free ? 'Free' : (
            <>
              {range && <span className="mr-1 font-sans text-[0.6875rem] font-normal text-fg-subtle">from</span>}
              {formatMoney(min, currency)}
            </>
          )}
        </span>
        <span className="font-sans text-[0.6875rem] font-normal text-brand-text">for {forGrade}</span>
        {gradeNote && <span className="sr-only">{gradeNote}</span>}
      </span>
    )
  }

  if (min === 0 && (max === 0 || max === null || max === undefined)) {
    return (
      <span className={cn('font-medium text-ok-text', text, className)}>Free</span>
    )
  }

  const hasRange = typeof max === 'number' && max > min
  const approx =
    currency && currency.toUpperCase() !== 'GBP' && typeof approxGbp === 'number' && approxGbp > 0
      ? `approx. ${formatMoney(Math.max(1, Math.round(approxGbp)), 'GBP')}`
      : null

  return (
    <span className={cn('type-numeric font-medium text-fg', text, approx && approxVisible && 'inline-flex flex-col items-end', className)} title={approx ?? undefined}>
      <span>
        {hasRange && <span className="mr-1 font-sans text-[0.6875rem] font-normal text-fg-subtle">from</span>}
        {formatMoney(min, currency)}
      </span>
      {approx && approxVisible && <span className="font-sans text-[0.6875rem] font-normal text-fg-subtle">{approx}</span>}
    </span>
  )
}

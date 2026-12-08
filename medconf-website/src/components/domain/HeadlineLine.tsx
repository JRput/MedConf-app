import { cn } from '@/lib/utils'
import type { HeadlinePrice } from '@/lib/headline-prices'

/**
 * The one compact headline line on a directory row/card: "Standard £450 · Trainee £300 · Student £150".
 * Renders nothing when the event's tiers could not be mapped (see lib/headline-prices.ts), so callers
 * drop it in unconditionally. Items never break mid-price; the line wraps between items at 390 px.
 */
export function HeadlineLine({ items, className }: { items?: readonly HeadlinePrice[] | null; className?: string }) {
  if (!items || items.length === 0) return null
  return (
    <p
      className={cn('flex min-w-0 flex-wrap items-baseline gap-x-2.5 gap-y-0.5 text-[0.8125rem] text-fg-muted', className)}
      aria-label={`Prices: ${items.map((h) => `${h.label} ${h.text}`).join(', ')}`}
    >
      {items.map((h) => (
        <span key={h.key + h.label} className="whitespace-nowrap">
          {h.label} <span className="type-numeric font-medium text-fg">{h.text}</span>
        </span>
      ))}
    </p>
  )
}

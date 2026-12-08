import { Tag } from 'lucide-react'
import type { HeadlinePrice } from '@/lib/headline-prices'

/**
 * Short price summary above the full fee table (Brief F §F3): up to three prices for today's booking
 * phase. Renders nothing when the tiers could not be mapped; the full table below is always unchanged.
 */
export function HeadlineSummary({ items }: { items: readonly HeadlinePrice[] }) {
  if (items.length === 0) return null
  return (
    <div className="rounded-lg border border-border bg-surface-muted px-4 py-3" data-testid="headline-summary">
      <p className="type-mono-label text-fg-subtle">Price now</p>
      <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-3 sm:flex sm:flex-wrap sm:gap-x-8">
        {items.map((h) => (
          <div key={h.key + h.label} className="min-w-0">
            <dt className="type-small text-fg-muted">{h.label}</dt>
            <dd className="type-numeric text-[1.125rem] font-semibold leading-tight text-fg-strong">{h.text}</dd>
            {h.note && (
              <dd className="mt-0.5 flex items-center gap-1 type-caption text-warn-text">
                {h.phase === 'early' && <Tag className="size-3 shrink-0" strokeWidth={1.75} aria-hidden />}
                {h.note}
              </dd>
            )}
          </div>
        ))}
      </dl>
      <p className="mt-2 type-caption text-fg-subtle">All fees are in the table below.</p>
    </div>
  )
}

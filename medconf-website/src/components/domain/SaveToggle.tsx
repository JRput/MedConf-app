'use client'

import { Bookmark } from 'lucide-react'
import { cn } from '@/lib/utils'

/**
 * Presentational save control — no data access, so it works identically in the
 * directory, the detail page and the /design tile. W2 wires it to `useSaved`.
 *
 * Press feedback is the shared `.press` class (scale 0.97, 160 ms); the fill animates over 150 ms.
 *
 * It sits inside a row whose whole surface is a link, so it needs its own
 * stacking context (`relative z-10`) to stay clickable, and a ::after box that
 * expands the hit area to 44px on touch without changing the visual size.
 */
export function SaveToggle({
  saved,
  onToggle,
  label,
  className,
}: {
  saved: boolean
  onToggle?: (next: boolean) => void
  /** Event name, so screen readers hear which row is being saved. */
  label?: string
  className?: string
}) {
  return (
    <button
      type="button"
      aria-pressed={saved}
      aria-label={`${saved ? 'Remove' : 'Save'}${label ? ` ${label}` : ''}`}
      onClick={(e) => {
        e.preventDefault()
        e.stopPropagation()
        onToggle?.(!saved)
      }}
      className={cn(
        'press relative z-10 inline-flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-md',
        'text-fg-subtle transition-colors duration-150',
        'hover-fine:hover:bg-surface-active hover-fine:hover:text-fg',
        'focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg focus-visible:outline-none',
        // 44x44 touch target without a 44px visual footprint
        'after:absolute after:top-1/2 after:left-1/2 after:size-11 after:-translate-x-1/2 after:-translate-y-1/2 after:content-[""]',
        saved && 'text-brand-text hover-fine:hover:text-brand-text',
        className
      )}
    >
      {/* Fill is a class (not the fill attribute) so the change is a 150 ms colour transition, not a snap. */}
      <Bookmark
        className={cn('size-[18px] transition-[fill] duration-150', saved ? 'fill-current' : 'fill-transparent')}
        strokeWidth={1.75}
        aria-hidden
      />
    </button>
  )
}

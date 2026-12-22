// A tick that draws itself (stroke-dashoffset, 180 ms, --ease-out) the moment a section becomes complete.
// The SVG is always mounted, so a transition runs only on a real false -> true change: a section that is already
// complete when the page opens (restored draft, resubmit) shows its tick at once. `ring` shows an empty circle while
// incomplete (the summary card); without it only the tick exists (the section header badge, which has its own circle).
// Reduced motion: globals.css limits transitions to opacity/stroke on elements with a transition class; the tick
// then appears with a fade instead of a draw.

import { cn } from '@/lib/utils'

export function SectionTick({ complete, ring = false, className }: { complete: boolean; ring?: boolean; className?: string }) {
  return (
    <svg
      viewBox="0 0 16 16"
      fill="none"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
      className={cn('size-4 shrink-0', className)}
      data-complete={complete ? 'true' : 'false'}
    >
      {ring && (
        <circle
          cx="8"
          cy="8"
          r="6.25"
          strokeWidth="1.5"
          className={cn('stroke-fg-subtle transition-opacity duration-150 ease-[var(--ease-out)]', complete ? 'opacity-0' : 'opacity-100')}
        />
      )}
      <path
        d="M3.5 8.5l3 3 6-7"
        pathLength={1}
        strokeWidth="2"
        strokeDasharray={1}
        strokeDashoffset={complete ? 0 : 1}
        className={cn(
          'stroke-current transition-[stroke-dashoffset,opacity] duration-[180ms] ease-[var(--ease-out)]',
          complete ? 'opacity-100' : 'opacity-0'
        )}
      />
    </svg>
  )
}

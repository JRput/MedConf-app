import { cn } from '@/lib/utils'
import { SITE_NAME } from '@/lib/site'

// Barlow Condensed is narrow, so its sizes sit a step above the old Figtree ones; the tile box and the line height
// (leading-none) stay within the header row, which keeps its own fixed height.
const SIZES = {
  sm: { tile: 'size-7 text-[0.875rem]', word: 'text-[1.25rem]' },
  md: { tile: 'size-8 text-[1rem]', word: 'text-[1.375rem]' },
} as const

/**
 * The MediCon mark: a rounded brand-teal square with "MC" in white Barlow Condensed 700, plus an
 * optional wordmark "MediCon" in Barlow Condensed 700, as written (owner, 21 Dec 2026). Placeholder lettering until
 * the owner's later font change:
 * the same tile is drawn by `app/icon.tsx` and `app/apple-icon.tsx`.
 * Server component; wrap in a link at the call site.
 */
export function Logo({
  size = 'md',
  wordmark = true,
  className,
}: {
  size?: keyof typeof SIZES
  wordmark?: boolean
  className?: string
}) {
  const s = SIZES[size]
  return (
    <span className={cn('inline-flex items-center gap-2.5', className)} {...(wordmark ? {} : { role: 'img', 'aria-label': SITE_NAME })}>
      <span
        aria-hidden
        className={cn(
          'flex shrink-0 items-center justify-center rounded-[7px] bg-brand font-poster font-bold leading-none tracking-[0.02em] text-fg-onbrand',
          s.tile
        )}
      >
        MC
      </span>
      {wordmark && (
        <span className={cn('font-poster font-bold leading-none tracking-[0.005em] text-fg-strong', s.word)}>
          {SITE_NAME}
        </span>
      )}
    </span>
  )
}

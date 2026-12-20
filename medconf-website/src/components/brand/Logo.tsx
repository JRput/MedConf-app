import { cn } from '@/lib/utils'
import { SITE_NAME } from '@/lib/site'

const SIZES = {
  sm: { tile: 'size-7 text-xs', word: 'text-[1.0625rem]' },
  md: { tile: 'size-8 text-[0.8125rem]', word: 'text-[1.125rem]' },
} as const

/**
 * The MediCon mark: a rounded brand-teal square with "MC" in white Figtree 700, plus an
 * optional wordmark in Figtree 600. Placeholder lettering until the owner supplies fonts:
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
          'flex shrink-0 items-center justify-center rounded-[7px] bg-brand font-display font-bold leading-none tracking-[0.01em] text-fg-onbrand',
          s.tile
        )}
      >
        MC
      </span>
      {wordmark && (
        <span className={cn('font-display font-semibold leading-none tracking-[-0.01em] text-fg-strong', s.word)}>
          {SITE_NAME}
        </span>
      )}
    </span>
  )
}

import { cn } from '@/lib/utils'
import { SITE_NAME } from '@/lib/site'

/*
 * The MediCon logo from the owner's logo pack (UX_ROADMAP/brand/MediCon logo/, 23 Dec 2026): the "MC" mark and the
 * "MediCon" name, drawn exactly as supplied (the name's lettering is the artwork, not the site font).
 *
 * - The mark is inlined (two small paths) so its two colours follow the page: --logo-mark-a / --logo-mark-b.
 * - The name is a 28 KB outline, so it is NOT inlined on every page: it is a CSS mask over the cached file
 *   /brand/medicon-wordmark.svg, painted with --logo-word. The file keeps the artwork's full 620-unit height, so the
 *   name sits exactly where the pack puts it next to the mark.
 * - Colours live in globals.css: "Cream" on light pages, "Midnight" in dark mode and inside .band-ink (the footer),
 *   CanvasText in high-contrast mode.
 *
 * Proportions come from the pack's full logo (viewBox 2260 × 620): mark 498.5 wide, gap 140, name 1621.4 wide.
 * Server component; wrap in a link at the call site.
 */
const ART_H = 620
const MARK_W = 498.546
const GAP = 140
const WORD_W = 1621.44

const HEIGHTS = { sm: 28, md: 32 } as const

export function Logo({
  size = 'md',
  wordmark = true,
  className,
}: {
  size?: keyof typeof HEIGHTS
  wordmark?: boolean
  className?: string
}) {
  const h = HEIGHTS[size]
  const scale = h / ART_H
  return (
    <span role="img" aria-label={SITE_NAME} className={cn('inline-flex shrink-0 items-center', className)}>
      <svg
        aria-hidden
        focusable="false"
        viewBox={`0 0 ${MARK_W} ${ART_H}`}
        width={round(MARK_W * scale)}
        height={h}
        className="block shrink-0 overflow-visible"
      >
        <path
          fill="var(--logo-mark-a)"
          d="M65.830 422.482L65.830 242.038A187.195 187.195 0 0 1 92.038 156.312L92.038 452.430L146.636 514.823L146.636 98.096A187.195 187.195 0 0 1 184.075 78.173L184.075 557.607L238.674 620.000L238.674 0.000A252.713 252.713 0 0 0 65.830 422.482Z"
        />
        <path
          fill="var(--logo-mark-b)"
          d="M266.753 0.000L266.753 620.000L442.892 418.715A252.713 252.713 0 0 0 498.546 310.793L430.502 310.793A187.195 187.195 0 0 1 393.071 376.158L321.351 458.116L321.351 78.173A187.195 187.195 0 0 1 430.502 193.796L498.546 193.796A252.713 252.713 0 0 0 266.753 0.000Z"
        />
      </svg>
      {wordmark && (
        <span
          aria-hidden
          className="logo-word block shrink-0 bg-[var(--logo-word)]"
          style={{
            width: round(WORD_W * scale),
            height: h,
            marginLeft: round(GAP * scale),
            WebkitMaskImage: 'url(/brand/medicon-wordmark.svg)',
            maskImage: 'url(/brand/medicon-wordmark.svg)',
            WebkitMaskSize: '100% 100%',
            maskSize: '100% 100%',
            WebkitMaskRepeat: 'no-repeat',
            maskRepeat: 'no-repeat',
          }}
        />
      )}
    </span>
  )
}

function round(n: number) {
  return Math.round(n * 100) / 100
}

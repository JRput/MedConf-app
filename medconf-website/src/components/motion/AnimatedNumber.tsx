'use client'

import * as React from 'react'
import NumberFlow from '@number-flow/react'
import { formatNumber, type NumberFormatOptions } from '@/lib/motion/format'
import { cn } from '@/lib/utils'

/**
 * A number that rolls when it changes (NumberFlow, MIT, no cookies/storage/network).
 *
 * - First render shows the final value (also in server HTML and with JS off).
 * - It animates only when `value` changes after mount.
 * - `countUpOnView`: if the number starts below the fold, it is shown as 0 after hydration
 *   and counts up to `value` once when scrolled into view. On-screen at mount = no count-up.
 * - Reduced motion: NumberFlow honours the setting (no roll); the final value just appears.
 * - Accessibility: the visual digits are aria-hidden and a visually hidden span carries the
 *   final, formatted value, so assistive tech never reads a half-counted number.
 * - Tabular numerals, en-GB grouping.
 */
export function AnimatedNumber({
  value,
  format,
  countUpOnView = false,
  className,
  prefix,
  suffix,
}: {
  value: number
  format?: NumberFormatOptions
  countUpOnView?: boolean
  className?: string
  prefix?: string
  suffix?: string
}) {
  const rootRef = React.useRef<HTMLSpanElement | null>(null)
  // `armed` = waiting below the fold to count up; `shown` is what NumberFlow displays.
  const [armed, setArmed] = React.useState(false)
  const [instant, setInstant] = React.useState(false)

  React.useEffect(() => {
    if (!countUpOnView) return
    const el = rootRef.current
    if (!el || typeof IntersectionObserver === 'undefined') return
    if (el.getBoundingClientRect().top < window.innerHeight) return
    // Below the fold: park at 0 (no animation), count up once on view.
    setInstant(true)
    setArmed(true)
    const io = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return
        setInstant(false)
        setArmed(false)
        io.disconnect()
      },
      { threshold: 0.4 }
    )
    io.observe(el)
    return () => io.disconnect()
  }, [countUpOnView])

  const shown = armed ? 0 : value
  const final = `${prefix ?? ''}${formatNumber(value, format)}${suffix ?? ''}`

  return (
    <span ref={rootRef} className={cn('inline-block tabular-nums', className)}>
      <span className="sr-only">{final}</span>
      <span aria-hidden>
        <NumberFlow
          value={shown}
          locales="en-GB"
          format={format}
          prefix={prefix}
          suffix={suffix}
          animated={!instant}
          className="tabular-nums"
        />
      </span>
    </span>
  )
}

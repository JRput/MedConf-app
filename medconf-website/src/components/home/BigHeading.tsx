// src/components/home/BigHeading.tsx
//
// The big-heading + mono-suffix style (KINETIC_PLAN §3, from kovalseo.com): a large display heading with a small
// uppercase mono suffix on the same baseline, e.g. "Closing soon" + "12 DEADLINES IN 14 DAYS". On public pages it
// reveals blur-to-sharp, once, below the fold only (Reveal never touches anything already on screen at load).
// Server component; Reveal is the only client island.

import { Reveal } from '@/components/motion/Reveal'
import { cn } from '@/lib/utils'

export function BigHeading({
  title,
  suffix,
  className,
  suffixClassName,
  id,
}: {
  title: string
  /** Honest, countable context, e.g. "12 deadlines in 14 days". Shown uppercase in mono. */
  suffix?: string
  className?: string
  suffixClassName?: string
  id?: string
}) {
  return (
    <Reveal
      as="h2"
      blur
      id={id}
      className={cn('font-display text-[clamp(1.625rem,1.2rem+1.4vw,2.25rem)] leading-[1.1] font-semibold tracking-[-0.025em] text-fg-strong', className)}
    >
      {title}
      {suffix && (
        <span
          className={cn(
            'type-mono-label ml-3 inline-block align-[0.4em] leading-tight font-medium tracking-[0.06em] text-fg-subtle sm:whitespace-nowrap',
            suffixClassName
          )}
        >
          {suffix}
        </span>
      )}
    </Reveal>
  )
}

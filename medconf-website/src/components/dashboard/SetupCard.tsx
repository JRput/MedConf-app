'use client'

// src/components/dashboard/SetupCard.tsx
//
// "Get set up": three guided steps with a progress bar (KINETIC_PLAN §5.6, mockup E). Shown at the top of the
// personal home while the user has nothing dated ahead in their saved events. A step's check is drawn in 200 ms
// when it flips to done; a step that is already done at first paint just shows ticked (no animation). The bar fills
// once when the card appears (a first-time moment, 300 ms, transform only).

import * as React from 'react'
import Link from 'next/link'
import { Button } from '@/components/ui/button'
import { AnimatedNumber } from '@/components/motion/AnimatedNumber'
import { setupProgress, type SetupStep } from '@/lib/profile/dashboard-home'
import { cn } from '@/lib/utils'

function Tick({ done }: { done: boolean }) {
  return (
    <span
      aria-hidden
      className={cn(
        'grid size-[22px] shrink-0 place-items-center rounded-full border-2 transition-[background-color,border-color] duration-200',
        done ? 'border-brand bg-brand' : 'border-border-strong bg-transparent'
      )}
    >
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" className="text-fg-onbrand">
        <path
          d="M5 12l5 5L20 7"
          pathLength={1}
          strokeDasharray={1}
          strokeDashoffset={done ? 0 : 1}
          style={{ transition: 'stroke-dashoffset 200ms var(--ease-out)' }}
          className="motion-reduce:!transition-none"
        />
      </svg>
    </span>
  )
}

export function SetupCard({ steps }: { steps: SetupStep[] }) {
  const { done, total, fraction } = setupProgress(steps)
  // The bar starts empty and fills once the card is on screen.
  const [shown, setShown] = React.useState(0)
  React.useEffect(() => {
    const raf = requestAnimationFrame(() => setShown(fraction))
    return () => cancelAnimationFrame(raf)
  }, [fraction])

  return (
    <section aria-labelledby="get-set-up" className="rounded-xl border border-border bg-surface p-5" data-testid="setup-card">
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="get-set-up" className="font-display text-[1.125rem] font-semibold tracking-[-0.015em] text-fg-strong">
          Get set up
        </h2>
        <p className="type-mono-label text-fg-subtle">
          <AnimatedNumber value={done} /> of {total} done
        </p>
      </div>
      <div
        role="progressbar"
        aria-label="Set-up progress"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={done}
        className="mt-3 mb-2 h-1 overflow-hidden rounded-full bg-surface-sunken"
      >
        <div
          className="h-full origin-left rounded-full bg-brand transition-transform duration-300 ease-[var(--ease-out)] motion-reduce:transition-none"
          style={{ transform: `scaleX(${shown})` }}
        />
      </div>
      <ol className="m-0 list-none p-0">
        {steps.map((step) => (
          <li key={step.id} className="flex items-center gap-3 border-t border-border-subtle py-3 first:border-t-0" data-done={step.done}>
            <Tick done={step.done} />
            <span className={cn('min-w-0 flex-1 text-[0.9375rem] leading-snug', step.done ? 'text-fg-subtle line-through' : 'text-fg')}>
              {step.label}
              {step.done && <span className="sr-only"> (done)</span>}
            </span>
            {!step.done && (
              <Button variant="outline" size="sm" asChild className="min-h-11 sm:min-h-0">
                <Link href={step.href}>{step.cta}</Link>
              </Button>
            )}
          </li>
        ))}
      </ol>
    </section>
  )
}

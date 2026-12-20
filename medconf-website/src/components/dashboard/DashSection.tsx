// src/components/dashboard/DashSection.tsx
//
// A dashboard section with the big-heading + mono-suffix style (KINETIC_PLAN §5.6): a display heading, a small
// uppercase mono suffix with the count ("12 EVENTS"), and an optional action on the right. Same pieces as the
// public homepage's BigHeading, at working-page size and with no reveal (this is a page people use every day).

import { AnimatedNumber } from '@/components/motion/AnimatedNumber'

/** A count that rolls when it changes, followed by its noun: "12 events". Renders nothing until `count` is known. */
export function CountSuffix({ count, noun }: { count: number | null; noun: string }) {
  if (count === null) return null
  return (
    <>
      <AnimatedNumber value={count} /> {noun}
    </>
  )
}

export function DashSection({
  title,
  suffix,
  action,
  children,
}: {
  title: string
  suffix?: React.ReactNode
  action?: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <section>
      <div className="mb-3.5 flex items-end justify-between gap-3">
        <h2 className="font-display text-[1.375rem] leading-[1.15] font-semibold tracking-[-0.02em] text-fg-strong">
          <span>{title}</span>
          {suffix ? (
            <span className="type-mono-label ml-3 inline-block align-[0.2em] leading-tight font-medium tracking-[0.06em] text-fg-subtle">
              {suffix}
            </span>
          ) : null}
        </h2>
        {action}
      </div>
      {children}
    </section>
  )
}

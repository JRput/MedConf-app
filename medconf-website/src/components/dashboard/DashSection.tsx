// src/components/dashboard/DashSection.tsx
//
// A dashboard section with the poster + mono-suffix style (KINETIC_PLAN §5.6, SITEWIDE_THEME_PLAN §2): a small poster
// title (type-poster-sm), a bracketed mono suffix with the count ("[ 12 EVENTS ]", chip-bracket), and an optional action on the
// right. Same pieces as the public homepage's section titles, at working-page size and with no reveal (this is a page
// people use every day).

import { AnimatedNumber } from '@/components/motion/AnimatedNumber'

/** A count that rolls when it changes, followed by its noun: "12 events". Renders nothing until `count` is known. */
export function CountSuffix({ count, noun }: { count: number | null; noun: string }) {
  if (count === null) return null
  // One span: the suffix sits inside chip-bracket (a flex row), where loose text nodes would lose their spaces.
  return (
    <span>
      <AnimatedNumber value={count} /> {noun}
    </span>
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
        <h2 className="type-poster-sm text-fg-strong">
          <span>{title}</span>
          {suffix ? (
            <span className="chip-bracket ml-3 align-[0.4em]">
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

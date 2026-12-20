// src/components/home/StatsRow.tsx
//
// Counts only — the live proof that the directory is worth signing up for.
// Every number is a facet or row count from the same fetches the page makes. Numbers count up once when they
// scroll into view (AnimatedNumber countUpOnView; already on screen at load or reduced motion = just the value).

import { AnimatedNumber } from '@/components/motion/AnimatedNumber'
import { CLOSING_SOON_DAYS, type HomeStats } from '@/lib/home-teaser'

export function StatsRow({ stats, nonClinicalCount = 0 }: { stats: HomeStats; nonClinicalCount?: number }) {
  const items = [
    { label: 'Clinical events listed', value: stats.events },
    { label: 'Societies', value: stats.societies },
    { label: 'Specialties', value: stats.specialties },
    { label: `Abstract deadlines in ${CLOSING_SOON_DAYS} days`, value: stats.closingSoon },
  ]
  return (
    <section aria-label="Directory at a glance" className="pb-16 sm:pb-20">
      <dl className="grid max-w-5xl grid-cols-2 gap-x-6 gap-y-8 border-t border-border pt-10 sm:grid-cols-4">
        {items.map((item) => (
          <div key={item.label}>
            <dt className="type-mono-label text-fg-subtle">{item.label}</dt>
            <dd className="type-numeric mt-1.5 text-[1.75rem] leading-none font-medium text-fg-strong">
              <AnimatedNumber value={item.value} countUpOnView />
            </dd>
          </div>
        ))}
      </dl>
      {nonClinicalCount > 0 && (
        <p className="mt-6 max-w-[60ch] text-[0.8125rem] text-fg-subtle">
          Counts show clinical events. {nonClinicalCount.toLocaleString('en-GB')} leadership, management and society events are hidden
          by default and can be switched on in the directory.
        </p>
      )}
    </section>
  )
}

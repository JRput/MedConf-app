// src/components/home/StatsRow.tsx
//
// "Live now" (mockup E): four real counts from the page's own data, in poster numerals, counting up once when they
// scroll into view (AnimatedNumber countUpOnView: already on screen at load, or reduced motion = just the value;
// assistive tech reads the final value only). A short note says what the numbers cover.

import { AnimatedNumber } from '@/components/motion/AnimatedNumber'
import { Reveal } from '@/components/motion/Reveal'
import { CLOSING_SOON_DAYS, type HomeStats } from '@/lib/home-teaser'
import { SITE_NAME } from '@/lib/site'
import s from './home.module.css'

export function statsNote(sourceCount: number | null, nonClinicalCount: number): string {
  const parts: string[] = []
  parts.push(
    nonClinicalCount > 0
      ? `Counts show clinical events (${nonClinicalCount.toLocaleString('en-GB')} leadership, management and society events are hidden by default).`
      : 'Counts show clinical events.'
  )
  parts.push(
    sourceCount ? `${sourceCount.toLocaleString('en-GB')} society feeds are re-checked every morning.` : 'Society feeds are re-checked every morning.'
  )
  parts.push(`${SITE_NAME} takes no bookings: you register with the organiser.`)
  return parts.join(' ')
}

export function StatsRow({ stats, nonClinicalCount = 0, sourceCount = null }: { stats: HomeStats; nonClinicalCount?: number; sourceCount?: number | null }) {
  const items = [
    { label: 'clinical events listed', value: stats.events },
    { label: 'societies', value: stats.societies },
    { label: 'specialties', value: stats.specialties },
    { label: `abstract deadlines in the next ${CLOSING_SOON_DAYS} days`, value: stats.closingSoon },
  ]
  return (
    <section className={s.sec} aria-labelledby="live-h" style={{ paddingTop: 0 }}>
      <div className={s.wrap}>
        <Reveal as="h2" id="live-h" className={`${s.poster} ${s.h2}`}>
          Live <span className={s.acc}>now</span>
        </Reveal>
        <dl className={s.stats}>
          {items.map((item) => (
            <div key={item.label}>
              <dt>{item.label}</dt>
              <dd>
                <AnimatedNumber value={item.value} countUpOnView />
              </dd>
            </div>
          ))}
        </dl>
        <p className={s.note}>{statsNote(sourceCount, nonClinicalCount)}</p>
      </div>
    </section>
  )
}

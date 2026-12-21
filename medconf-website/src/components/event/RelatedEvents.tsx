import { Reveal } from '@/components/motion/Reveal'
import { EventCardCompact } from '@/components/domain/EventCardCompact'
import type { DirectoryEvent } from '@/lib/directory'

/** Up to 4 nearby events in the same canonical specialty — presentational
 *  only; the save-state wiring that the directory gives EventCardCompact
 *  isn't available here (no client state on this server-rendered section),
 *  so save just isn't offered on these cards. */
export function RelatedEvents({ events }: { events: DirectoryEvent[] }) {
  if (events.length === 0) return null

  return (
    <section id="ev-related" className="scroll-mt-32 space-y-3 xl:scroll-mt-24">
      <Reveal as="h2" className="type-poster-xs text-fg-strong">Related events</Reveal>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {events.map((e) => (
          <EventCardCompact key={e.id} event={e} />
        ))}
      </div>
    </section>
  )
}

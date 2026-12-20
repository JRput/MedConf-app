'use client'

// /saved: the saved list with a collapse when a row is unsaved (KINETIC_PLAN §5.8). The hook drops the id at once;
// AnimatePresence keeps the row mounted while its height and opacity run to 0 (200 ms, exits faster than entries),
// so the rows below close up instead of jumping. Height is the one sanctioned non-transform property (no transform
// equivalent for closing a gap). Reduced motion: instant. The Undo toast comes from useSaved, not from here.

import { AnimatePresence, useReducedMotion } from 'motion/react'
import * as m from 'motion/react-m'
import { EventRow } from '@/components/domain/EventRow'
import { EventCardCompact } from '@/components/domain/EventCardCompact'
import type { DirectoryEvent } from '@/lib/directory'

const EASE_OUT = [0.23, 1, 0.32, 1] as const

export function SavedEventList({
  events,
  savedIds,
  onToggleSave,
}: {
  events: DirectoryEvent[]
  savedIds: Set<number>
  onToggleSave: (id: number) => void
}) {
  const reduce = useReducedMotion()
  const exit = reduce
    ? { opacity: 0, transition: { duration: 0 } }
    : { height: 0, opacity: 0, transition: { duration: 0.2, ease: EASE_OUT } }

  return (
    <div>
      <div className="hidden overflow-hidden rounded-lg border border-border bg-surface sm:block">
        <AnimatePresence initial={false}>
          {events.map((event) => (
            <m.div key={event.id} initial={false} animate={{ height: 'auto', opacity: 1 }} exit={exit} style={{ overflow: 'hidden' }} className="border-b border-border-subtle last:border-b-0">
              <EventRow event={event} saved={savedIds.has(event.id)} onToggleSave={() => onToggleSave(event.id)} />
            </m.div>
          ))}
        </AnimatePresence>
      </div>
      <div className="sm:hidden">
        <AnimatePresence initial={false}>
          {events.map((event) => (
            <m.div key={event.id} initial={false} animate={{ height: 'auto', opacity: 1 }} exit={exit} style={{ overflow: 'hidden' }} className="pb-2.5">
              <EventCardCompact event={event} saved={savedIds.has(event.id)} onToggleSave={() => onToggleSave(event.id)} />
            </m.div>
          ))}
        </AnimatePresence>
      </div>
    </div>
  )
}
